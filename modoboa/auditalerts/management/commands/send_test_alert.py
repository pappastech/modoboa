"""Send a test alert to the configured recipients."""

from django.core.management.base import BaseCommand, CommandError

from modoboa.auditalerts import alerts
from modoboa.auditalerts.settings_def import parse_recipients


class Command(BaseCommand):
    help = "Send a test alert to the recipients set in Settings > Audit alerts."

    def handle(self, *args, **options):
        if not parse_recipients(alerts._param("recipients")):
            raise CommandError("No recipient is set in Settings > Audit alerts.")
        event = alerts.send_alert(
            "test", "test", "Test alert", ["This is a test of the audit alerts."]
        )
        if not event.delivered:
            raise CommandError(f"The test alert was not sent: {event.error}")
        self.stdout.write(f"Test alert sent to {event.recipients}.")
