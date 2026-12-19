"""Audit alert tests."""

import logging
from io import StringIO
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse

from modoboa.admin import factories as admin_factories, models as admin_models
from modoboa.auditalerts import models
from modoboa.core.loggers import audit
from modoboa.lib.tests import ModoAPITestCase

logger = logging.getLogger("modoboa.auth")


class AlertTestCase(ModoAPITestCase):

    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        super().setUpTestData()
        admin_factories.populate_database()

    def setUp(self):
        super().setUp()
        self.set_global_parameter("recipients", "me@example.test", app="auditalerts")

    def emit(self, action, **kwargs):
        with self.captureOnCommitCallbacks(execute=True):
            logger.info(action, extra=audit(action, **kwargs))

    def fail_login(self, ip="10.0.0.1", actor_name="victim"):
        self.emit("core.login.failed", actor_name=actor_name, ip=ip)


class EventRulesTestCase(AlertTestCase):

    def test_new_superadmin(self):
        self.emit("core.user.role_changed", actor_name="admin", role="SuperAdmins")
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["me@example.test"])
        self.assertIn("super administrator", message.subject)
        self.assertIn("By: admin", message.body)
        event = models.AlertEvent.objects.get()
        self.assertTrue(event.delivered)
        self.assertEqual(event.rule, "new_superadmin")

    def test_other_roles_are_ignored(self):
        self.emit("core.user.role_changed", actor_name="admin", role="Resellers")
        self.assertEqual(len(mail.outbox), 0)

    def test_domain_deleted(self):
        domain = admin_models.Domain.objects.get(name="test.com")
        with self.captureOnCommitCallbacks(execute=True):
            resp = self.client.post(reverse("v2:domain-delete", args=[domain.pk]))
        self.assertEqual(resp.status_code, 204)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("domain is deleted", mail.outbox[0].subject)
        self.assertIn("test.com", mail.outbox[0].body)

    def test_rule_can_be_turned_off(self):
        self.set_global_parameter("rule_domain_deleted", False, app="auditalerts")
        self.emit("admin.domain.deleted", actor_name="admin", domain="x.test")
        self.assertEqual(len(mail.outbox), 0)

    def test_rules_off_by_default(self):
        self.emit("core.api_token.created", actor_name="admin")
        self.emit("core.parameters.modified", actor_name="admin")
        self.assertEqual(len(mail.outbox), 0)
        self.set_global_parameter("rule_api_token_created", True, app="auditalerts")
        self.emit("core.api_token.created", actor_name="admin")
        self.assertEqual(len(mail.outbox), 1)

    def test_no_recipient_no_alert(self):
        self.set_global_parameter("recipients", "", app="auditalerts")
        self.emit("admin.domain.deleted", actor_name="admin")
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(models.AlertEvent.objects.count(), 0)

    def test_several_recipients(self):
        self.set_global_parameter(
            "recipients", "a@example.test, b@example.test;c@example.test", app="auditalerts"
        )
        self.emit("admin.domain.deleted", actor_name="admin")
        self.assertEqual(
            mail.outbox[0].to, ["a@example.test", "b@example.test", "c@example.test"]
        )


class FailedLoginRulesTestCase(AlertTestCase):

    def setUp(self):
        super().setUp()
        self.set_global_parameter("failed_logins_ip_threshold", 3, app="auditalerts")
        self.set_global_parameter(
            "failed_logins_account_threshold", 4, app="auditalerts"
        )

    def test_threshold_per_ip(self):
        for name in ("a", "b"):
            self.fail_login(actor_name=name)
        self.assertEqual(len(mail.outbox), 0)
        self.fail_login(actor_name="c")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("10.0.0.1", mail.outbox[0].subject)
        self.assertIn("3 failed logins", mail.outbox[0].body)

    def test_cooldown_and_other_ip(self):
        for _i in range(6):
            self.fail_login(actor_name=f"u{_i}")
        # One alert for the address, not one per extra attempt
        self.assertEqual(len(mail.outbox), 1)
        for _i in range(3):
            self.fail_login(ip="10.0.0.2", actor_name=f"v{_i}")
        self.assertEqual(len(mail.outbox), 2)

    def test_threshold_per_account(self):
        for i in range(4):
            self.fail_login(ip=f"10.0.1.{i}", actor_name="boss")
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("account: boss", mail.outbox[0].subject)

    def test_old_failures_do_not_count(self):
        from datetime import timedelta

        from django.utils import timezone

        from modoboa.core import models as core_models

        for _i in range(2):
            self.fail_login(actor_name=f"x{_i}")
        core_models.Log.objects.update(
            date_created=timezone.now() - timedelta(hours=2)
        )
        self.fail_login(actor_name="y")
        self.assertEqual(len(mail.outbox), 0)

    def test_rule_can_be_turned_off(self):
        self.set_global_parameter("rule_failed_logins_ip", False, app="auditalerts")
        for i in range(3):
            self.fail_login(actor_name=f"z{i}")
        self.assertEqual(len(mail.outbox), 0)


class RobustnessTestCase(AlertTestCase):

    def test_mail_failure_does_not_break_anything(self):
        with mock.patch(
            "modoboa.auditalerts.alerts.EmailMessage.send",
            side_effect=OSError("no mail server"),
        ):
            self.emit("admin.domain.deleted", actor_name="admin")
        event = models.AlertEvent.objects.get()
        self.assertFalse(event.delivered)
        self.assertIn("no mail server", event.error)

    def test_command(self):
        out = StringIO()
        call_command("send_test_alert", stdout=out)
        self.assertIn("me@example.test", out.getvalue())
        self.assertEqual(mail.outbox[0].subject.split("] ")[1], "Test alert")
        self.set_global_parameter("recipients", "", app="auditalerts")
        with self.assertRaises(CommandError):
            call_command("send_test_alert", stdout=out)


class SettingsTestCase(AlertTestCase):

    def test_validation(self):
        url = reverse("v2:parameter-global-detail", args=["auditalerts"])
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()["params"]
        self.assertTrue(data["rule_domain_deleted"])
        self.assertFalse(data["rule_api_token_created"])
        data["recipients"] = "not-an-address"
        resp = self.client.put(url, data, format="json")
        self.assertEqual(resp.status_code, 400)
        data["recipients"] = "ok@example.test, other@example.test"
        data["rule_domain_deleted"] = False
        resp = self.client.put(url, data, format="json")
        self.assertEqual(resp.status_code, 200, resp.content)
        resp = self.client.get(url)
        self.assertFalse(resp.json()["params"]["rule_domain_deleted"])
        self.assertEqual(
            resp.json()["params"]["recipients"], "ok@example.test, other@example.test"
        )
