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


def validate_syslog_address(self, value):
    value = value.strip()
    if value.startswith("/"):
        return value
    host, _sep, port = value.rpartition(":")
    if _sep and (not host or not port.isdigit() or not 0 < int(port) < 65536):
        raise serializers.ValidationError(_("Use host:port or the path of a socket."))
    if not _sep and not value:
        raise serializers.ValidationError(_("An address is required."))
    return value


def validate_webhook_url(self, value):
    value = value.strip()
    if value and not value.lower().startswith(("http://", "https://")):
        raise serializers.ValidationError(_("The address must start with http:// or https://"))
    return value


def build_serializer():
    fields = {
        "recipients": serializers.CharField(
            default="", allow_blank=True, max_length=500
        ),
        "validate_recipients": validate_recipients,
    }
    fields.update(
        {
            "forward_syslog": serializers.BooleanField(default=False),
            "syslog_address": serializers.CharField(default="127.0.0.1:514", max_length=255),
            "syslog_protocol": serializers.ChoiceField(
                choices=[("udp", "UDP"), ("tcp", "TCP")], default="udp"
            ),
            "forward_webhook": serializers.BooleanField(default=False),
            "webhook_url": serializers.CharField(default="", allow_blank=True, max_length=500),
            "webhook_secret": serializers.CharField(default="", allow_blank=True, max_length=200),
            "validate_syslog_address": validate_syslog_address,
            "validate_webhook_url": validate_webhook_url,
        }
    )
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
            (
                "forwarding",
                {
                    "label": _("Forwarding"),
                    "params": collections.OrderedDict(
                        [
                            (
                                "forward_syslog",
                                {
                                    "label": _("Forward audit entries to syslog"),
                                    "help_text": _(
                                        "Every audit entry is also sent, as one JSON line, "
                                        "to a syslog server."
                                    ),
                                },
                            ),
                            (
                                "syslog_address",
                                {
                                    "label": _("Syslog server"),
                                    "help_text": _("host:port, or the path of a unix socket."),
                                    "display": "forward_syslog=true",
                                },
                            ),
                            (
                                "syslog_protocol",
                                {
                                    "label": _("Syslog protocol"),
                                    "display": "forward_syslog=true",
                                },
                            ),
                            (
                                "forward_webhook",
                                {
                                    "label": _("Forward audit entries to a webhook"),
                                    "help_text": _(
                                        "Every audit entry is POSTed as JSON "
                                        "(up to three attempts when the server fails)."
                                    ),
                                },
                            ),
                            (
                                "webhook_url",
                                {
                                    "label": _("Webhook address"),
                                    "display": "forward_webhook=true",
                                },
                            ),
                            (
                                "webhook_secret",
                                {
                                    "label": _("Webhook secret"),
                                    "help_text": _(
                                        "When set, each request carries an "
                                        "X-Modoboa-Signature header: the HMAC-SHA256 "
                                        "of the body, as sha256=<hex>."
                                    ),
                                    "display": "forward_webhook=true",
                                },
                            ),
                        ]
                    ),
                },
            ),
        ]
    )
