"""Helpers: import of reports and computation of the overall status."""

import datetime

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import models

# A category is "overdue" when its last success is older than this many times
# its configured interval.
OVERDUE_FACTOR = 2


class ReportError(Exception):
    """Raised when a report cannot be understood."""


def _dt(value, field):
    result = parse_datetime(value) if isinstance(value, str) else None
    if result is None:
        raise ReportError(f"invalid or missing date/time for '{field}'")
    if timezone.is_naive(result):
        result = timezone.make_aware(result)
    return result


def import_report(data):
    """Store one report (a dict). Return (run, created).

    Importing the same ``uid`` twice is harmless: the existing run is returned.
    """
    for key in ("uid", "category", "status", "started"):
        if key not in data:
            raise ReportError(f"missing '{key}'")
    if data["status"] not in (models.BackupRun.STATUS_OK, models.BackupRun.STATUS_FAILED):
        raise ReportError("status must be 'ok' or 'failed'")
    items = data.get("items") or []
    if not isinstance(items, list):
        raise ReportError("'items' must be a list")
    with transaction.atomic():
        run, created = models.BackupRun.objects.get_or_create(
            uid=data["uid"],
            defaults={
                "host": data.get("host", ""),
                "category": data["category"],
                "status": data["status"],
                "started": _dt(data["started"], "started"),
                "finished": _dt(data["finished"], "finished") if data.get("finished") else None,
                "every_days": data.get("every_days"),
                "keep_days": data.get("keep_days"),
                "message": data.get("message", ""),
            },
        )
        if created:
            models.BackupItem.objects.bulk_create(
                models.BackupItem(
                    run=run,
                    name=item["name"],
                    path=item.get("path", ""),
                    size_bytes=item.get("size_bytes"),
                    status=item.get("status", models.BackupRun.STATUS_OK),
                    message=item.get("message", ""),
                )
                for item in items
            )
    return run, created


def category_summary(category, now=None):
    """Summarise one category from its stored runs."""
    now = now or timezone.now()
    runs = models.BackupRun.objects.filter(category=category)
    last = runs.first()
    last_ok = runs.filter(status=models.BackupRun.STATUS_OK).first()
    every_days = last.every_days if last else None
    overdue = False
    state = "ok"
    if last_ok is None:
        state = "never_succeeded"
    elif every_days:
        limit = datetime.timedelta(days=every_days * OVERDUE_FACTOR)
        overdue = now - last_ok.started > limit
    if last is not None and last.status == models.BackupRun.STATUS_FAILED:
        state = "failing"
    elif overdue:
        state = "overdue"
    return {
        "category": category,
        "state": state,
        "every_days": every_days,
        "last_run": last,
        "last_success": last_ok,
    }


def overall_summary(now=None):
    """Summary of every category ever reported."""
    categories = (
        models.BackupRun.objects.order_by("category")
        .values_list("category", flat=True)
        .distinct()
    )
    return [category_summary(c, now) for c in categories]
