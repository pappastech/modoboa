"""App related models."""

import datetime
import logging

from django.db import models, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from modoboa.admin import lib as admin_lib

from . import constants
from . import lib


class DNSRecordManager(models.Manager):
    """Custom manager for DNSRecord."""

    def get_or_create_for_domain(self, domain, rtype, ttl=7200):
        """Get or create DNS record for given domain.

        DNS queries are not performed while `ttl` (in seconds) is still valid.

        The stored result is only replaced once the new lookup has given an
        answer. If the lookup itself fails (timeout, unreachable servers), the
        previous result is kept and returned: a glitch must not turn a good
        record into a missing one. A record that really does not exist is
        still removed.
        """
        now = timezone.now()
        queryset = self.get_queryset().filter(domain=domain, type=rtype)
        record = queryset.filter(updated__gt=now).first()
        if record:
            return record

        record = DNSRecord(domain=domain, type=rtype)
        try:
            record.get_dns_record(strict=True)
        except admin_lib.DNSLookupError as err:
            logging.getLogger("modoboa.dns").warning(
                "Keeping the previous %s result of %s: %s", rtype, domain, err
            )
            return queryset.first()
        if record.value:
            record.check_syntax(ttl)
        with transaction.atomic():
            queryset.delete()
            if not record.value:
                return None
            record.save()
        return record


class DNSRecord(models.Model):
    """A model to store DNS records for Domain."""

    domain = models.ForeignKey("admin.Domain", on_delete=models.CASCADE)
    type = models.CharField(max_length=15, choices=constants.DNS_RECORD_TYPES)
    value = models.TextField(blank=True)
    is_valid = models.BooleanField(default=False)
    error = models.CharField(max_length=50, null=True, blank=True)
    updated = models.DateTimeField(default=timezone.now)

    objects = DNSRecordManager()

    def __str__(self):
        return f"{self.domain} ({self.type}): {self.value}"

    def get_dns_record(self, strict=False):
        """Retrieve corresponding DNS record.

        With strict, raise DNSLookupError if the lookup could not be done.
        """
        if self.type == "dkim":
            self.value = lib.get_dkim_record(
                self.domain.name, self.domain.dkim_key_selector, strict=strict
            )
        else:
            func = getattr(lib, f"get_{self.type}_record")
            self.value = func(self.domain.name, strict=strict)

    def check_syntax(self, ttl=7200):
        """Check record syntax."""
        try:
            func = getattr(lib, f"check_{self.type}_syntax")
            result = func(self.value)
        except lib.DNSSyntaxError as err:
            self.error = str(err)[:50]
            self.updated = timezone.now()
            return
        except AttributeError:
            pass

        if self.type == "dkim" and result != self.domain.dkim_public_key:
            self.error = _("Public key mismatchs")
            self.updated = timezone.now()
            return

        self.error = ""
        self.is_valid = True
        self.updated = timezone.now() + datetime.timedelta(seconds=ttl)
