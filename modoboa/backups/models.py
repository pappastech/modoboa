"""Models used to keep track of backup runs reported by an external tool."""

import uuid

from django.db import models
from django.utils.translation import gettext_lazy as _


class BackupRun(models.Model):
    """One execution of one backup category (database, configuration, mail...)."""

    STATUS_OK = "ok"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = (
        (STATUS_OK, _("Successful")),
        (STATUS_FAILED, _("Failed")),
    )

    uid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        help_text="Identifier chosen by the reporting tool; makes imports idempotent.",
    )
    host = models.CharField(max_length=255, blank=True, default="")
    category = models.CharField(max_length=32, db_index=True)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES)
    started = models.DateTimeField()
    finished = models.DateTimeField(null=True, blank=True)
    every_days = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Configured interval for this category, used to detect overdue backups.",
    )
    keep_days = models.PositiveIntegerField(null=True, blank=True)
    message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-started"]
        indexes = [models.Index(fields=["category", "-started"])]

    def __str__(self):
        return f"{self.category} {self.started:%Y-%m-%d %H:%M} ({self.status})"

    @property
    def duration_seconds(self):
        if self.finished is None:
            return None
        return int((self.finished - self.started).total_seconds())

    @property
    def total_size(self):
        return self.items.aggregate(total=models.Sum("size_bytes"))["total"] or 0


class BackupItem(models.Model):
    """One file or object produced by a run (a database dump, a domain archive...)."""

    run = models.ForeignKey(BackupRun, related_name="items", on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    path = models.CharField(max_length=1024, blank=True, default="")
    size_bytes = models.BigIntegerField(null=True, blank=True)
    status = models.CharField(max_length=16, choices=BackupRun.STATUS_CHOICES)
    message = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.status})"
