"""Models used to keep track of Bayes training batches reported by an external tool."""

import uuid

from django.db import models
from django.utils.translation import gettext_lazy as _


class BayesRun(models.Model):
    """One execution of the nightly training batch (dry or live)."""

    MODE_DRY = "dry"
    MODE_LIVE = "live"
    MODE_CHOICES = ((MODE_DRY, _("Dry run")), (MODE_LIVE, _("Learning")))
    STATUS_OK = "ok"
    STATUS_FAILED = "failed"
    STATUS_CHOICES = ((STATUS_OK, _("Successful")), (STATUS_FAILED, _("Failed")))

    uid = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        help_text="Identifier chosen by the reporting tool; makes imports idempotent.",
    )
    host = models.CharField(max_length=255, blank=True, default="")
    mode = models.CharField(max_length=8, choices=MODE_CHOICES)
    status = models.CharField(max_length=16, choices=STATUS_CHOICES)
    started = models.DateTimeField(db_index=True)
    finished = models.DateTimeField(null=True, blank=True)
    message = models.TextField(blank=True, default="")

    # Bayes database counters before / after the run (null when unreadable).
    spam_before = models.PositiveIntegerField(null=True, blank=True)
    ham_before = models.PositiveIntegerField(null=True, blank=True)
    tokens_before = models.PositiveIntegerField(null=True, blank=True)
    spam_after = models.PositiveIntegerField(null=True, blank=True)
    ham_after = models.PositiveIntegerField(null=True, blank=True)
    tokens_after = models.PositiveIntegerField(null=True, blank=True)

    spam_candidates = models.PositiveIntegerField(default=0)
    ham_candidates = models.PositiveIntegerField(default=0)
    spam_selected = models.PositiveIntegerField(default=0)
    ham_selected = models.PositiveIntegerField(default=0)
    spam_learned = models.PositiveIntegerField(default=0)
    ham_learned = models.PositiveIntegerField(default=0)

    settings = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-started"]

    def __str__(self):
        return f"bayes {self.mode} {self.started:%Y-%m-%d %H:%M} ({self.status})"

    @property
    def duration_seconds(self):
        if self.finished is None:
            return None
        return int((self.finished - self.started).total_seconds())


class BayesUserStat(models.Model):
    """Candidate and selected message counts for one mailbox in a run."""

    run = models.ForeignKey(BayesRun, related_name="users", on_delete=models.CASCADE)
    user = models.CharField(max_length=320)
    spam_candidates = models.PositiveIntegerField(default=0)
    ham_candidates = models.PositiveIntegerField(default=0)
    spam_selected = models.PositiveIntegerField(default=0)
    ham_selected = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["user"]

    def __str__(self):
        return self.user


class TrustedSource(models.Model):
    """A domain (all its mailboxes) or one mailbox whose mail may train the Bayes database.

    Exactly one of ``domain`` and ``mailbox`` is set. Deleting the domain or
    the mailbox removes the entry.
    """

    domain = models.ForeignKey(
        "admin.Domain", null=True, blank=True, related_name="+", on_delete=models.CASCADE
    )
    mailbox = models.ForeignKey(
        "admin.Mailbox", null=True, blank=True, related_name="+", on_delete=models.CASCADE
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["domain__name", "mailbox__domain__name", "mailbox__address"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(domain__isnull=False, mailbox__isnull=True)
                    | models.Q(domain__isnull=True, mailbox__isnull=False)
                ),
                name="bayes_source_domain_xor_mailbox",
            ),
            models.UniqueConstraint(
                fields=["domain"], condition=models.Q(domain__isnull=False),
                name="bayes_source_unique_domain",
            ),
            models.UniqueConstraint(
                fields=["mailbox"], condition=models.Q(mailbox__isnull=False),
                name="bayes_source_unique_mailbox",
            ),
        ]

    @property
    def kind(self):
        return "domain" if self.domain_id else "mailbox"

    @property
    def name(self):
        return self.domain.name if self.domain_id else self.mailbox.full_address

    def __str__(self):
        return f"{self.kind} {self.name}"
