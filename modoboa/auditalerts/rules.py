"""The alert rules. Adding a rule = adding an entry to RULES.

An *event* rule fires for one audit entry (matched on its action code); a
*threshold* rule fires when failed logins pile up inside a time window. Each
rule gets an on/off switch in the settings (parameter ``rule_<id>``).
"""

from dataclasses import dataclass
from typing import Callable

from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Rule:
    id: str
    label: object  # lazy string
    help_text: object
    default: bool
    kind: str  # "event" or "threshold"
    actions: tuple  # audit action codes that can trigger the rule
    match: Callable | None = None  # event rules: extra condition on the log
    group_by: str | None = None  # threshold rules: "ip_address" or "actor_name"
    threshold_param: str | None = None


RULES = (
    Rule(
        id="new_superadmin",
        label=_("A new super administrator appears"),
        help_text=_("An account is given the super administrator role."),
        default=True,
        kind="event",
        actions=("core.user.role_changed",),
        match=lambda log: log.extra.get("role") == "SuperAdmins",
    ),
    Rule(
        id="domain_deleted",
        label=_("A domain is deleted"),
        help_text=_("A mail domain is removed."),
        default=True,
        kind="event",
        actions=("admin.domain.deleted",),
    ),
    Rule(
        id="failed_logins_ip",
        label=_("Repeated failed logins from one IP address"),
        help_text=_("Failed web logins from the same address inside the window."),
        default=True,
        kind="threshold",
        actions=("core.login.failed", "core.login.tfa_failed"),
        group_by="ip_address",
        threshold_param="failed_logins_ip_threshold",
    ),
    Rule(
        id="failed_logins_account",
        label=_("Repeated failed logins against one account"),
        help_text=_("Failed web logins for the same account inside the window."),
        default=True,
        kind="threshold",
        actions=("core.login.failed", "core.login.tfa_failed"),
        group_by="actor_name",
        threshold_param="failed_logins_account_threshold",
    ),
    Rule(
        id="api_token_created",
        label=_("An API token is created"),
        help_text=_("Someone creates an API access token."),
        default=False,
        kind="event",
        actions=("core.api_token.created",),
    ),
    Rule(
        id="tfa_removed",
        label=_("Two-factor authentication is removed"),
        help_text=_("An authenticator app or a security key is removed."),
        default=False,
        kind="event",
        actions=("core.tfa.totp_disabled", "core.tfa.fido_key_removed"),
    ),
    Rule(
        id="parameters_modified",
        label=_("Global settings are modified"),
        help_text=_("Someone changes the global settings (including these alerts)."),
        default=False,
        kind="event",
        actions=("core.parameters.modified",),
    ),
)

RULES_BY_ID = {rule.id: rule for rule in RULES}
