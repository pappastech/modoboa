"""Before and after values in audit entries."""

import json

from reversion import revisions as reversion

from django.urls import reverse

from modoboa.admin import factories as admin_factories, models as admin_models
from modoboa.core import handlers, models
from modoboa.lib.tests import ModoAPITestCase


class AuditChangesTestCase(ModoAPITestCase):

    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        super().setUpTestData()
        admin_factories.populate_database()

    def _patch_account(self, **data):
        mailbox = admin_models.Mailbox.objects.get(
            address="user", domain__name="test.com"
        )
        payload = {"username": "user@test.com", "role": "SimpleUsers", **data}
        resp = self.client.patch(
            reverse("v1:account-detail", args=[mailbox.user.pk]),
            payload,
            format="json",
        )
        self.assertEqual(resp.status_code, 200, resp.content)
        return mailbox.user

    def _last_user_log(self):
        return (
            models.Log.objects.filter(action="core.user.modified")
            .order_by("-pk")
            .first()
        )

    def test_modification_lists_changed_fields(self):
        self._patch_account(first_name="Alice")
        self._patch_account(first_name="Bob")
        changes = self._last_user_log().extra["changes"]
        self.assertEqual(changes["first_name"], {"old": "Alice", "new": "Bob"})
        # Unchanged fields are not listed
        self.assertNotIn("username", changes)

    def test_password_hash_is_never_copied(self):
        """Passwords are not even tracked in the version history."""
        self._patch_account(first_name="Alice")
        user = self._patch_account(first_name="Alice", password="Sup3rSecret!x")
        stored = json.dumps(self._last_user_log().extra)
        self.assertNotIn("Sup3rSecret", stored)
        self.assertNotIn(models.User.objects.get(pk=user.pk).password, stored)

    def test_sensitive_fields_are_masked(self):
        domain = admin_models.Domain.objects.get(name="test.com")
        for path in ("/secret/key-one.pem", "/secret/key-two.pem"):
            with reversion.create_revision():
                domain.dkim_private_key_path = path
                domain.save()
        log = models.Log.objects.filter(action="admin.domain.modified").latest("pk")
        self.assertEqual(
            log.extra["changes"]["dkim_private_key_path"], {"masked": True}
        )
        self.assertNotIn("key-two", json.dumps(log.extra))

    def test_value_formatting(self):
        self.assertEqual(handlers._audit_value(None), None)
        self.assertEqual(handlers._audit_value({3, 1}), [1, 3])
        self.assertEqual(len(handlers._audit_value("x" * 500)), 203)

    def test_creation_has_no_changes(self):
        resp = self.client.post(
            reverse("v2:domain-list"), {"name": "chg.tld"}, format="json"
        )
        self.assertEqual(resp.status_code, 201)
        log = models.Log.objects.get(action="admin.domain.created")
        self.assertNotIn("changes", log.extra)

    def test_api_exposes_changes(self):
        self._patch_account(first_name="Alice")
        self._patch_account(first_name="Bob")
        resp = self.client.get(reverse("v2:log-list"), {"action": "core.user.modified"})
        self.assertEqual(resp.status_code, 200)
        entry = resp.json()["results"][0]
        self.assertEqual(entry["extra"]["changes"]["first_name"]["new"], "Bob")
