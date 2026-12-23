"""Backup status tests."""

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


def make_report(category="db", status="ok", started=None, every_days=1, items=None, **kw):
    started = started or timezone.now()
    data = {
        "uid": str(uuid.uuid4()),
        "host": "testhost",
        "category": category,
        "status": status,
        "started": started.isoformat(),
        "finished": (started + datetime.timedelta(seconds=30)).isoformat(),
        "every_days": every_days,
        "keep_days": 60,
        "items": items
        if items is not None
        else [
            {"name": "modoboa", "path": "/b/modoboa.sql.gz", "size_bytes": 1000, "status": "ok"},
            {"name": "amavis", "path": "/b/amavis.sql.gz", "size_bytes": 5000, "status": "ok"},
        ],
    }
    data.update(kw)
    return data


class ImportTestCase(ModoTestCase):
    def test_import_creates_run_and_items(self):
        run, created = lib.import_report(make_report())
        self.assertTrue(created)
        self.assertEqual(run.items.count(), 2)
        self.assertEqual(run.total_size, 6000)
        self.assertEqual(run.duration_seconds, 30)

    def test_import_is_idempotent(self):
        report = make_report()
        lib.import_report(report)
        run, created = lib.import_report(report)
        self.assertFalse(created)
        self.assertEqual(models.BackupRun.objects.count(), 1)
        self.assertEqual(models.BackupItem.objects.count(), 2)

    def test_invalid_reports(self):
        bad_date = make_report()
        bad_date["started"] = "not a date"
        for bad in (
            {"category": "db"},
            make_report(status="weird"),
            bad_date,
            make_report(items="nope"),
        ):
            with self.assertRaises(lib.ReportError):
                lib.import_report(bad)
        self.assertEqual(models.BackupRun.objects.count(), 0)

    def test_naive_datetime_accepted(self):
        report = make_report()
        report["started"] = "2026-12-06T03:30:00"
        report["finished"] = "2026-12-06T03:31:00"
        run, _ = lib.import_report(report)
        self.assertTrue(timezone.is_aware(run.started))
        self.assertEqual(run.duration_seconds, 60)

    def test_command(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fp:
            json.dump(make_report(), fp)
        out = io.StringIO()
        call_command("backup_import", fp.name, stdout=out)
        self.assertIn("imported", out.getvalue())
        out = io.StringIO()
        call_command("backup_import", fp.name, stdout=out)
        self.assertIn("already present", out.getvalue())
        self.assertEqual(models.BackupRun.objects.count(), 1)

    def test_command_reports_bad_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fp:
            fp.write("{not json")
        with self.assertRaises(CommandError):
            call_command("backup_import", fp.name, stderr=io.StringIO())


class SummaryTestCase(ModoTestCase):
    def setUp(self):
        super().setUp()
        self.now = timezone.now()

    def _state(self, category="db"):
        return lib.category_summary(category, now=self.now)["state"]

    def test_ok(self):
        lib.import_report(make_report(started=self.now - datetime.timedelta(hours=5)))
        self.assertEqual(self._state(), "ok")

    def test_failing_when_latest_run_failed(self):
        lib.import_report(make_report(started=self.now - datetime.timedelta(days=1)))
        lib.import_report(make_report(status="failed", started=self.now - datetime.timedelta(hours=1)))
        summary = lib.category_summary("db", now=self.now)
        self.assertEqual(summary["state"], "failing")
        self.assertIsNotNone(summary["last_success"])

    def test_overdue(self):
        lib.import_report(make_report(every_days=1, started=self.now - datetime.timedelta(days=3)))
        self.assertEqual(self._state(), "overdue")
        lib.import_report(make_report(category="mail", every_days=7, started=self.now - datetime.timedelta(days=10)))
        self.assertEqual(self._state("mail"), "ok")

    def test_never_succeeded(self):
        lib.import_report(make_report(status="failed"))
        # failing takes precedence once a failure is the latest run
        self.assertEqual(self._state(), "failing")
        summary = lib.category_summary("db", now=self.now)
        self.assertIsNone(summary["last_success"])

    def test_overall_lists_every_category(self):
        for cat in ("db", "config", "mail"):
            lib.import_report(make_report(category=cat))
        self.assertEqual([s["category"] for s in lib.overall_summary()], ["config", "db", "mail"])

    def test_calendar_backups_are_a_category_of_their_own(self):
        # Reported by mail-backup for Radicale (calendars and contacts), daily
        for cat in ("db", "config", "mail", "radicale"):
            lib.import_report(make_report(category=cat, every_days=1))
        categories = [s["category"] for s in lib.overall_summary()]
        self.assertEqual(categories, ["config", "db", "mail", "radicale"])
        self.assertEqual(lib.category_summary("radicale", now=self.now)["state"], "ok")


class ApiTestCase(ModoAPITestCase):
    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        super().setUpTestData()
        admin_factories.populate_database()

    def setUp(self):
        super().setUp()
        lib.import_report(make_report(category="db"))
        lib.import_report(make_report(category="mail", status="failed", every_days=7, items=[]))

    def test_superuser_can_list_and_filter(self):
        url = reverse("v2:backup-run-list")
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 2)
        resp = self.client.get(url + "?category=mail")
        self.assertEqual(resp.json()["count"], 1)
        resp = self.client.get(url + "?status=ok")
        self.assertEqual(resp.json()["results"][0]["category"], "db")

    def test_detail_has_items(self):
        run = models.BackupRun.objects.get(category="db")
        resp = self.client.get(reverse("v2:backup-run-detail", args=[run.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual({i["name"] for i in resp.json()["items"]}, {"modoboa", "amavis"})
        self.assertEqual(resp.json()["total_size"], 6000)

    def test_summary(self):
        resp = self.client.get(reverse("v2:backup-run-summary"))
        self.assertEqual(resp.status_code, 200)
        by_cat = {s["category"]: s for s in resp.json()}
        self.assertEqual(by_cat["db"]["state"], "ok")
        self.assertEqual(by_cat["mail"]["state"], "failing")
        self.assertIsNone(by_cat["mail"]["last_success"])

    def test_non_superuser_forbidden(self):
        user = core_models.User.objects.get(username="admin@test.com")
        self.assertFalse(user.is_superuser)
        self.authenticate_user(user)
        resp = self.client.get(reverse("v2:backup-run-list"))
        self.assertEqual(resp.status_code, 403)
        resp = self.client.get(reverse("v2:backup-run-summary"))
        self.assertEqual(resp.status_code, 403)

    def test_anonymous_rejected(self):
        self.client.credentials()
        resp = self.client.get(reverse("v2:backup-run-list"))
        self.assertIn(resp.status_code, (401, 403))

    def test_read_only(self):
        resp = self.client.post(reverse("v2:backup-run-list"), {"category": "db"})
        self.assertEqual(resp.status_code, 405)
