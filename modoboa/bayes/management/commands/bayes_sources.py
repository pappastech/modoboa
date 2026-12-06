"""Print the trusted training sources (JSON) for the bayes-train batch."""

import json

from django.core.management.base import BaseCommand

from modoboa.bayes import lib


class Command(BaseCommand):
    """Write {"domains": [...], "mailboxes": [...]} on standard output."""

    help = "Print the domains and mailboxes trusted for Bayes learning (JSON)."

    def handle(self, *args, **options):
        self.stdout.write(json.dumps(lib.trusted_sources()))
