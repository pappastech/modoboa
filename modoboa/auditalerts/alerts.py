"""Evaluate the rules for an audit entry and send the alerts."""

import datetime
import logging

from django.contrib.sites.models import Site
from django.core.mail import EmailMessage
from django.utils import timezone
from django.utils.translation import override

from modoboa.core.models import Log
from modoboa.parameters import tools as param_tools

from . import models
from .rules import RULES
from .settings_def import parse_recipients

logger = logging.getLogger("modoboa.audit")

APP = "auditalerts"
KEEP_DAYS = 90


def _param(name):
    return param_tools.get_global_parameter(name, app=APP)


def _recently_sent(rule_id, key, minutes):
    since = timezone.now() - datetime.timedelta(minutes=minutes)
    return models.AlertEvent.objects.filter(
        rule=rule_id, key=key, created__gte=since
    ).exists()


def _describe(log):
    lines = [
        f"Time: {timezone.localtime(log.date_created):%Y-%m-%d %H:%M:%S %Z}",
        f"Event: {log.message}",
    ]
    if log.actor_name:
        lines.append(f"By: {log.actor_name}")
    if log.ip_address:
        lines.append(f"From IP address: {log.ip_address}")
    if log.object_repr:
        lines.append(f"About: {log.object_repr}")
    if log.domain:
        lines.append(f"Domain: {log.domain}")
    return lines


def _evaluate(rule, log):
    """Return (key, subject, details) when the rule fires for this entry."""
    if log.action not in rule.actions:
        return None
    if rule.kind == "event":
        if rule.match is not None and not rule.match(log):
            return None
        return str(log.pk), str(rule.label), _describe(log)
    # Threshold rule: failed logins of the same IP address / account
    value = getattr(log, rule.group_by)
    if not value:
        return None
    window = _param("failed_logins_window")
    since = timezone.now() - datetime.timedelta(minutes=window)
    count = Log.objects.filter(
        action__in=rule.actions, date_created__gte=since, **{rule.group_by: value}
    ).count()
    threshold = _param(rule.threshold_param)
    if count < threshold:
        return None
    what = "IP address" if rule.group_by == "ip_address" else "account"
    details = [
        f"{count} failed logins in the last {window} minutes for {what} {value}.",
        "",
        "Latest entry:",
        *_describe(log),
    ]
    return value, f"{rule.label}: {value}", details


def send_alert(rule_id, key, subject, details):
    """Send one alert to the configured recipients and record it."""
    recipients = parse_recipients(_param("recipients"))
    event = models.AlertEvent.objects.create(
        rule=rule_id, key=key, subject=subject[:255], recipients=", ".join(recipients)
    )
    try:
        domain = Site.objects.get_current().domain
        sender = param_tools.get_global_parameter("sender_address", app="core")
        body = "\n".join(
            [f"Modoboa alert from {domain}", "", *details, "", "Alert rule: " + rule_id]
        )
        EmailMessage(
            subject=f"[Modoboa {domain}] {subject}",
            body=body,
            from_email=sender,
            to=recipients,
        ).send()
        event.delivered = True
    except Exception as exc:  # an alert must never break the audited action
        event.error = str(exc)[:1000]
        logger.error("Could not send the %s alert", rule_id, exc_info=True)
    event.save(update_fields=["delivered", "error"])
    limit = timezone.now() - datetime.timedelta(days=KEEP_DAYS)
    models.AlertEvent.objects.filter(created__lt=limit).delete()
    return event


def process_log(log):
    """Check every enabled rule against a new audit entry."""
    if not log.action or not parse_recipients(_param("recipients")):
        return
    cooldown = _param("cooldown")
    with override("en"):
        for rule in RULES:
            if not _param(f"rule_{rule.id}"):
                continue
            result = _evaluate(rule, log)
            if result is None:
                continue
            key, subject, details = result
            if rule.kind == "threshold" and _recently_sent(rule.id, key, cooldown):
                continue
            send_alert(rule.id, key, subject, details)
