"""Import Bayes training reports (JSON) produced by the bayes-train batch."""

import json
import sys

from django.core.management.base import BaseCommand, CommandError

from modoboa.bayes import lib


class Command(BaseCommand):
    """Read one or more JSON report files (or stdin with '-') and store them."""

    help = "Import Bayes training run reports (JSON). Importing a report twice is harmless."

    def add_arguments(self, parser):
        parser.add_argument("files", nargs="+", help="report files, or '-' for stdin")

    def handle(self, *args, **options):
        failed = 0
        for name in options["files"]:
            try:
                if name == "-":
                    data = json.load(sys.stdin)
                else:
                    with open(name, encoding="utf-8") as fp:
                        data = json.load(fp)
                run, created = lib.import_report(data)
            except (OSError, ValueError, lib.ReportError, KeyError, TypeError) as exc:
                failed += 1
                self.stderr.write(f"{name}: {exc}")
                continue
            self.stdout.write(
                f"{name}: {'imported' if created else 'already present'} "
                f"{run.mode} {run.uid}"
            )
        if failed:
            raise CommandError(f"{failed} report(s) could not be imported")
