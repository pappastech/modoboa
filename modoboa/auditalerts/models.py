"""Alerts that were sent (also used for the repeat cooldown)."""

from django.db import models


class AlertEvent(models.Model):
    """One alert, sent or attempted."""

    rule = models.CharField(max_length=50)
    # What the alert is about (an IP address, an account...), for the cooldown
    key = models.CharField(max_length=255, blank=True)
    subject = models.CharField(max_length=255)
    created = models.DateTimeField(auto_now_add=True, db_index=True)
    recipients = models.TextField(blank=True)
    delivered = models.BooleanField(default=False)
    error = models.TextField(blank=True)

    class Meta:
        ordering = ["-created"]
        indexes = [models.Index(fields=["rule", "key", "created"])]
