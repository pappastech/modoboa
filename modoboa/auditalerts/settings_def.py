"""Settings of the alerts: the serializer and the layout of the settings page."""

import collections

from django.core.validators import validate_email
from django.utils.translation import gettext_lazy as _

from rest_framework import serializers

from .rules import RULES

NUMBERS = (
    # name, default, label, help
    (
        "failed_logins_ip_threshold",
        10,
        _("Failed logins per IP address"),
        _("Number of failed logins from one address that triggers the alert."),
    ),
    (
        "failed_logins_account_threshold",
        5,
        _("Failed logins per account"),
        _("Number of failed logins for one account that triggers the alert."),
    ),
    (
        "failed_logins_window",
        10,
        _("Failed logins window (minutes)"),
        _("Failed logins are counted over this period."),
    ),
    (
        "cooldown",
        60,
        _("Do not repeat the same alert for (minutes)"),
        _("The same alert (same rule, same IP address or account) is sent at most once in this period."),
    ),
)


def parse_recipients(value: str) -> list[str]:
    return [item for item in (value or "").replace(";", ",").replace(" ", ",").split(",") if item]


def validate_recipients(self, value):
    for address in parse_recipients(value):
        try:
            validate_email(address)
        except Exception:
            raise serializers.ValidationError(
                _("%(address)s is not a valid email address.") % {"address": address}
            )
    return value


def build_serializer():
    fields = {
        "recipients": serializers.CharField(
            default="", allow_blank=True, max_length=500
        ),
        "validate_recipients": validate_recipients,
    }
    for rule in RULES:
        fields[f"rule_{rule.id}"] = serializers.BooleanField(default=rule.default)
    for name, default, *_rest in NUMBERS:
        fields[name] = serializers.IntegerField(default=default, min_value=1, max_value=100000)
    return type("AuditAlertsParametersSerializer", (serializers.Serializer,), fields)


def build_struct():
    rules = collections.OrderedDict(
        (
            f"rule_{rule.id}",
            {"label": rule.label, "help_text": rule.help_text},
        )
        for rule in RULES
    )
    numbers = collections.OrderedDict()
    for name, _default, label, help_text in NUMBERS:
        numbers[name] = {"label": label, "help_text": help_text}
    # Thresholds are only shown when their rule is enabled
    numbers["failed_logins_ip_threshold"]["display"] = "rule_failed_logins_ip=true"
    numbers["failed_logins_account_threshold"]["display"] = "rule_failed_logins_account=true"
    return collections.OrderedDict(
        [
            (
                "general",
                {
                    "label": _("General"),
                    "params": collections.OrderedDict(
                        [
                            (
                                "recipients",
                                {
                                    "label": _("Send alerts to"),
                                    "help_text": _(
                                        "Email addresses, separated by commas. "
                                        "No alert is sent while this is empty."
                                    ),
                                },
                            ),
                        ]
                    ),
                },
            ),
            ("rules", {"label": _("Alerts"), "params": rules}),
            ("thresholds", {"label": _("Thresholds"), "params": numbers}),
        ]
    )
