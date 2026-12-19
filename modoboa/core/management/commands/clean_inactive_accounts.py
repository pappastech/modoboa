"""Inactive accounts cleanup tool."""

import logging
from datetime import UTC, datetime

from dateutil.relativedelta import relativedelta

from django.apps import apps
from django.contrib.sites.models import Site
from django.core.mail import EmailMessage
from django.core.management.base import BaseCommand, CommandError
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone

from modoboa.parameters import tools as param_tools
from ... import models
from ...loggers import audit

audit_logger = logging.getLogger("modoboa.admin")


class Command(BaseCommand):
    """Management command to clean inactive accounts."""

    help = "Inactive accounts cleanup"  # NOQA:A003

    def add_arguments(self, parser):
        """Add extra arguments to command line."""
        parser.add_argument(
            "--delete",
            action="store_true",
            default=False,
            help="Delete inactive accounts (default is to disable)",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help="Only look for inactive accounts, no action",
        )
        parser.add_argument(
            "--silent",
            action="store_true",
            default=False,
            help="Enable silent mode (no question)",
        )
        parser.add_argument(
            "--verbose", action="store_true", default=False, help="Enable verbose mode"
        )
        parser.add_argument(
            "--notify",
            action="store_true",
            default=False,
            help="Email the accounts disabled or deleted to the recipients "
            "of the audit alerts (Settings > Audit alerts)",
        )

    def _describe(self, qset):
        """Return (username, last web login, last mail login) of each account."""
        last_mail_access = (
            models.MailLogin.objects.filter(username=OuterRef("username"))
            .order_by("-last_access")
            .values("last_access")[:1]
        )
        qset = qset.annotate(last_mail_access=Subquery(last_mail_access))
        rows = []
        for account in qset.values("username", "last_login", "last_mail_access"):
            last_mail_login = account["last_mail_access"]
            if last_mail_login is not None:
                last_mail_login = datetime.fromtimestamp(last_mail_login, tz=UTC)
            rows.append((account["username"], account["last_login"], last_mail_login))
        return rows

    def _log_inactive_accounts(self, rows):
        """Log inactive accounts found."""
        print("The following inactive accounts have been found:", file=self.stdout)
        for username, last_login, last_mail_login in rows:
            print(
                f"> {username}\n    (last login: {last_login}, "
                f"last mail login: {last_mail_login})",
                file=self.stdout,
            )

    def _recipients(self):
        """Recipients of the audit alerts, checked before any account is changed."""
        if not apps.is_installed("modoboa.auditalerts"):
            raise CommandError("--notify needs the modoboa.auditalerts application")
        from modoboa.auditalerts.settings_def import parse_recipients

        recipients = parse_recipients(
            param_tools.get_global_parameter("recipients", app="auditalerts")
        )
        if not recipients:
            raise CommandError("No recipient set in Settings > Audit alerts")
        return recipients

    def _notify(self, recipients, rows, action, threshold):
        """Email the list of accounts to the recipients of the audit alerts."""
        domain = Site.objects.get_current().domain
        past = "disabled" if action == "disable" else "deleted"
        lines = [
            f"{len(rows)} account(s) {past} on {domain}: no login for "
            f"{threshold} days, neither to the web interface nor from a mail client.",
            "",
        ]
        for username, last_login, last_mail_login in rows:
            lines.append(
                f"  {username}  (last web login: {last_login or 'never'}, "
                f"last mail login: {last_mail_login or 'never'})"
            )
        if action == "disable":
            lines += [
                "",
                "They cannot log in, but incoming mail is still delivered to their "
                "mailbox. To restore one, open the account in Modoboa "
                "(Identities) and enable it.",
            ]
        EmailMessage(
            subject=f"[Modoboa {domain}] {len(rows)} inactive account(s) {past}",
            body="\n".join(lines),
            from_email=param_tools.get_global_parameter("sender_address", app="core"),
            to=recipients,
        ).send()

    def handle(self, *args, **options):
        """Command entry point."""
        if not param_tools.get_global_parameter("enable_inactive_accounts"):
            if options["verbose"]:
                print("Inactive accounts detection is disabled.", file=self.stdout)
            return
        inactive_account_threshold = param_tools.get_global_parameter(
            "inactive_account_threshold"
        )
        recipients = self._recipients() if options["notify"] else []
        limit = timezone.now() - relativedelta(days=inactive_account_threshold)
        mail_logins = models.MailLogin.objects.values("username")
        recent_mail_logins = mail_logins.filter(last_access__gte=int(limit.timestamp()))
        # Accounts that never logged in, on the web or by IMAP/POP3, are kept
        qset = models.User.objects.filter(
            Q(last_login__lt=limit)
            | Q(last_login__isnull=True, username__in=mail_logins),
            is_active=True,
            is_superuser=False,
        ).exclude(username__in=recent_mail_logins)
        if not qset.exists():
            return
        rows = self._describe(qset) if (options["verbose"] or options["notify"]) else []
        if options["verbose"]:
            self._log_inactive_accounts(rows)
        if options["dry_run"]:
            return
        action = "delete" if options["delete"] else "disable"
        if not options["silent"]:
            answer = input(f"Do you want to {action} those accounts? (y/N) ")
            if not answer.lower().startswith("y"):
                return
        code = "core.user.deleted_inactive" if action == "delete" else "core.user.disabled_inactive"
        verb = "deleted" if action == "delete" else "disabled"
        for account in qset:
            audit_logger.info(
                "Account %s %s for inactivity (no login for %s days)",
                account.username,
                verb,
                inactive_account_threshold,
                extra=audit(code, actor_name="system", obj=account),
            )
        if action == "disable":
            for account in qset:
                account.revoke_oauth2_tokens()
            qset.update(is_active=False)
        else:
            qset.delete()
        if options["notify"]:
            self._notify(recipients, rows, action, inactive_account_threshold)
