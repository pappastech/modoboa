"""Management commands tests."""

from dateutil.relativedelta import relativedelta

from django.core.management import call_command
from django.utils import timezone

from modoboa.lib.tests import ModoTestCase
from .. import factories, models


class ManagementCommandTestCase(ModoTestCase):
    """Management commands tests."""

    databases = "__all__"

    def test_qcleanup(self):
        """Test qcleanup command."""
        factories.create_spam("user@test.com", rs="D")
        call_command("qcleanup")
        self.assertEqual(models.Quarantine.objects.count(), 0)
        self.assertEqual(models.Msgs.objects.count(), 0)
        self.assertEqual(models.Maddr.objects.count(), 0)
        self.assertEqual(models.Msgrcpt.objects.count(), 0)

        factories.create_spam("user@test.com", rs="D")
        msgrcpt = factories.create_spam("user@test.com", rs="R")
        call_command("qcleanup")
        # Should not raise anything
        msgrcpt.refresh_from_db()

        self.set_global_parameter("released_msgs_cleanup", True)
        call_command("qcleanup")
        with self.assertRaises(models.Msgrcpt.DoesNotExist):
            msgrcpt.refresh_from_db()

        msgrcpt = factories.create_spam("user@test.com")
        msgrcpt.mail.time_num = int(
            (timezone.now() - relativedelta(days=40)).strftime("%s")
        )
        msgrcpt.mail.save(update_fields=["time_num"])
        self.set_global_parameter("max_messages_age", 30)
        call_command("qcleanup")
        with self.assertRaises(models.Msgrcpt.DoesNotExist):
            msgrcpt.refresh_from_db()

    def _age(self, msgrcpt, days):
        msgrcpt.mail.time_num = int(
            (timezone.now() - relativedelta(days=days)).strftime("%s")
        )
        msgrcpt.mail.save(update_fields=["time_num"])

    def test_qcleanup_delivered_mail_has_its_own_age(self):
        """Delivered mail is purged with max_clean_messages_age, held mail with
        max_messages_age."""
        self.set_global_parameter("max_messages_age", 30)
        self.set_global_parameter("max_clean_messages_age", 10)
        old_clean = factories.create_delivered("user@test.com")
        old_spammy = factories.create_delivered("user@test.com", content="Y")
        recent_clean = factories.create_delivered("user@test.com")
        old_spam = factories.create_spam("user@test.com")
        older_spam = factories.create_spam("user@test.com")
        self._age(old_clean, 12)
        self._age(old_spammy, 12)
        self._age(recent_clean, 5)
        self._age(old_spam, 12)
        self._age(older_spam, 40)

        call_command("qcleanup")

        for gone in (old_clean, old_spammy, older_spam):
            with self.assertRaises(models.Msgrcpt.DoesNotExist):
                gone.refresh_from_db()
        # Not yet past their own limit
        recent_clean.refresh_from_db()
        old_spam.refresh_from_db()
