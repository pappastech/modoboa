"""Bayes training report tests."""

import datetime
import io
import json
import tempfile
import uuid

from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from django.utils import timezone

from modoboa.admin import factories as admin_factories
from modoboa.core import models as core_models
from modoboa.lib.tests import ModoAPITestCase, ModoTestCase

from .. import lib, models


def make_report(mode="dry", status="ok", started=None, **kw):
    """Same shape as the report written by the bayes-train batch."""
    started = started or timezone.now()
    data = {
        "uid": str(uuid.uuid4()),
        "host": "testhost",
        "mode": mode,
        "status": status,
        "started": started.isoformat(),
        "finished": (started + datetime.timedelta(seconds=4)).isoformat(),
        "message": "",
        "bayes_before": {"spam": 241, "ham": 413, "tokens": 127700, "last_expire": 0},
        "bayes_after": {"spam": 241, "ham": 413, "tokens": 127700, "last_expire": 0},
        "totals": {
            "spam_candidates": 4, "ham_candidates": 1, "spam_selected": 4,
            "ham_selected": 1, "spam_learned": 0, "ham_learned": 0,
            "sample_fetch_ok": 3, "errors": 0,
        },
        "users": [
            {"user": "a@test.com", "spam_candidates": 4, "ham_candidates": 0,
             "spam_selected": 4, "ham_selected": 0},
            {"user": "b@test.com", "spam_candidates": 0, "ham_candidates": 1,
             "spam_selected": 0, "ham_selected": 1},
        ],
        "settings": {"MIN_AGE": "1d", "MAX_PER_USER": "200"},
    }
    data.update(kw)
    return data


class ImportTestCase(ModoTestCase):
    def test_import_creates_run_and_users(self):
        run, created = lib.import_report(make_report())
        self.assertTrue(created)
        self.assertEqual(run.users.count(), 2)
        self.assertEqual(run.spam_candidates, 4)
        self.assertEqual(run.tokens_before, 127700)
        self.assertEqual(run.duration_seconds, 4)
        self.assertEqual(run.settings["MIN_AGE"], "1d")

    def test_import_is_idempotent(self):
        report = make_report()
        lib.import_report(report)
        run, created = lib.import_report(report)
        self.assertFalse(created)
        self.assertEqual(models.BayesRun.objects.count(), 1)
        self.assertEqual(models.BayesUserStat.objects.count(), 2)

    def test_database_state_may_be_missing(self):
        run, _ = lib.import_report(make_report(bayes_before=None, bayes_after=None))
        self.assertIsNone(run.spam_before)
        self.assertIsNone(run.tokens_after)

    def test_invalid_reports(self):
        for bad in (
            make_report(mode="maybe"),
            make_report(status="weird"),
            {**make_report(), "started": "yesterday"},
            make_report(users="x"),
            make_report(totals={"spam_learned": -1}),
            make_report(bayes_after={"spam": "many"}),
            ["not", "a", "dict"],
        ):
            with self.assertRaises(lib.ReportError, msg=str(bad)):
                lib.import_report(bad)
        missing = make_report()
        del missing["started"]
        with self.assertRaises(lib.ReportError):
            lib.import_report(missing)
        self.assertEqual(models.BayesRun.objects.count(), 0)


class SummaryTestCase(ModoTestCase):
    def test_never_ran(self):
        self.assertEqual(lib.overall_summary()["state"], "never_ran")

    def test_dry_run_state_then_live(self):
        lib.import_report(make_report(mode="dry"))
        self.assertEqual(lib.overall_summary()["state"], "dry_run")
        lib.import_report(make_report(mode="live"))
        summary = lib.overall_summary()
        self.assertEqual(summary["state"], "ok")
        self.assertEqual(summary["last_live_run"].mode, "live")

    def test_failing(self):
        lib.import_report(make_report(mode="live"))
        lib.import_report(make_report(mode="live", status="failed", message="sa-learn failed"))
        self.assertEqual(lib.overall_summary()["state"], "failing")

    def test_overdue(self):
        old = timezone.now() - datetime.timedelta(days=3)
        lib.import_report(make_report(mode="live", started=old))
        self.assertEqual(lib.overall_summary()["state"], "overdue")


class CommandTestCase(ModoTestCase):
    def test_import_files_and_stdin(self):
        report = make_report()
        with tempfile.NamedTemporaryFile("w", suffix=".json") as fp:
            json.dump(report, fp)
            fp.flush()
            out = io.StringIO()
            call_command("bayes_import", fp.name, stdout=out)
            self.assertIn("imported", out.getvalue())
            out = io.StringIO()
            call_command("bayes_import", fp.name, stdout=out)
            self.assertIn("already present", out.getvalue())
        self.assertEqual(models.BayesRun.objects.count(), 1)

    def test_bad_file_fails(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as fp:
            fp.write("{nope")
            fp.flush()
            with self.assertRaises(CommandError):
                call_command("bayes_import", fp.name, stderr=io.StringIO())
        with self.assertRaises(CommandError):
            call_command("bayes_import", "/nonexistent.json", stderr=io.StringIO())


class ApiTestCase(ModoAPITestCase):
    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        super().setUpTestData()
        admin_factories.populate_database()

    def setUp(self):
        super().setUp()
        lib.import_report(make_report(mode="dry"))
        lib.import_report(make_report(mode="live", status="failed", message="boom", users=[]))

    def test_list_and_filter(self):
        url = reverse("v2:bayes-run-list")
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 2)
        self.assertEqual(self.client.get(url + "?mode=live").json()["count"], 1)
        self.assertEqual(self.client.get(url + "?status=ok").json()["results"][0]["mode"], "dry")

    def test_detail_has_users_and_settings(self):
        run = models.BayesRun.objects.get(mode="dry")
        resp = self.client.get(reverse("v2:bayes-run-detail", args=[run.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual({u["user"] for u in resp.json()["users"]}, {"a@test.com", "b@test.com"})
        self.assertEqual(resp.json()["settings"]["MAX_PER_USER"], "200")

    def test_summary(self):
        resp = self.client.get(reverse("v2:bayes-run-summary"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["state"], "failing")
        self.assertEqual(resp.json()["last_live_run"]["message"], "boom")

    def test_non_superuser_forbidden(self):
        user = core_models.User.objects.get(username="admin@test.com")
        self.assertFalse(user.is_superuser)
        self.authenticate_user(user)
        self.assertEqual(self.client.get(reverse("v2:bayes-run-list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("v2:bayes-run-summary")).status_code, 403)

    def test_anonymous_rejected(self):
        self.client.credentials()
        self.assertIn(self.client.get(reverse("v2:bayes-run-list")).status_code, (401, 403))

    def test_read_only(self):
        self.assertEqual(self.client.post(reverse("v2:bayes-run-list"), {"mode": "dry"}).status_code, 405)
