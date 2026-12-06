"""Helpers: import of reports and computation of the overall state."""

import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import models

# The batch runs nightly: no report for this long means it stopped running.
STALE_AFTER = datetime.timedelta(days=2)


class ReportError(Exception):
    """Raised when a report cannot be understood."""


def _dt(value, field):
    result = parse_datetime(value) if isinstance(value, str) else None
    if result is None:
        raise ReportError(f"invalid or missing date/time for '{field}'")
    if timezone.is_naive(result):
        result = timezone.make_aware(result)
    return result


def _int(value, field):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ReportError(f"'{field}' must be a non-negative integer")
    return value


def import_report(data):
    """Store one report (a dict). Return (run, created).

    Importing the same ``uid`` twice is harmless: the existing run is returned.
    """
    if not isinstance(data, dict):
        raise ReportError("report must be a JSON object")
    for key in ("uid", "mode", "status", "started"):
        if key not in data:
            raise ReportError(f"missing '{key}'")
    if data["mode"] not in (models.BayesRun.MODE_DRY, models.BayesRun.MODE_LIVE):
        raise ReportError("mode must be 'dry' or 'live'")
    if data["status"] not in (models.BayesRun.STATUS_OK, models.BayesRun.STATUS_FAILED):
        raise ReportError("status must be 'ok' or 'failed'")
    users = data.get("users") or []
    if not isinstance(users, list):
        raise ReportError("'users' must be a list")
    totals = data.get("totals") or {}
    before = data.get("bayes_before") or {}
    after = data.get("bayes_after") or {}
    values = {
        "host": data.get("host", ""),
        "mode": data["mode"],
        "status": data["status"],
        "started": _dt(data["started"], "started"),
        "finished": _dt(data["finished"], "finished") if data.get("finished") else None,
        "message": data.get("message", ""),
        "spam_before": _int(before.get("spam"), "bayes_before.spam"),
        "ham_before": _int(before.get("ham"), "bayes_before.ham"),
        "tokens_before": _int(before.get("tokens"), "bayes_before.tokens"),
        "spam_after": _int(after.get("spam"), "bayes_after.spam"),
        "ham_after": _int(after.get("ham"), "bayes_after.ham"),
        "tokens_after": _int(after.get("tokens"), "bayes_after.tokens"),
        "settings": data.get("settings") or {},
    }
    for key in ("spam_candidates", "ham_candidates", "spam_selected",
                "ham_selected", "spam_learned", "ham_learned"):
        values[key] = _int(totals.get(key), f"totals.{key}") or 0
    with transaction.atomic():
        run, created = models.BayesRun.objects.get_or_create(uid=data["uid"], defaults=values)
        if created:
            models.BayesUserStat.objects.bulk_create(
                models.BayesUserStat(
                    run=run,
                    user=u["user"],
                    spam_candidates=u.get("spam_candidates", 0),
                    ham_candidates=u.get("ham_candidates", 0),
                    spam_selected=u.get("spam_selected", 0),
                    ham_selected=u.get("ham_selected", 0),
                )
                for u in users
            )
    return run, created


def overall_summary(now=None):
    """State of the training batch: last run, last learning run, health."""
    now = now or timezone.now()
    runs = models.BayesRun.objects.all()
    last = runs.first()
    last_live = runs.filter(mode=models.BayesRun.MODE_LIVE).first()
    if last is None:
        state = "never_ran"
    elif last.status == models.BayesRun.STATUS_FAILED:
        state = "failing"
    elif now - last.started > STALE_AFTER:
        state = "overdue"
    elif last.mode == models.BayesRun.MODE_DRY:
        state = "dry_run"
    else:
        state = "ok"
    return {"state": state, "last_run": last, "last_live_run": last_live}


def trusted_sources():
    """What the training batch may learn from, as set in the web interface.

    Returns {"domains": [...], "mailboxes": [...]}: every mailbox of the
    listed domains, plus the listed mailboxes on their own.
    """
    sources = models.TrustedSource.objects.select_related("domain", "mailbox__domain")
    domains = sorted({s.domain.name for s in sources if s.domain_id})
    mailboxes = sorted({s.mailbox.full_address for s in sources if s.mailbox_id})
    return {"domains": domains, "mailboxes": mailboxes}
