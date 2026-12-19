"""Hook into the audit trail."""

import logging

from django.db import transaction
from django.dispatch import receiver

from modoboa.core import signals as core_signals

from . import alerts


def _safe_process(log):
    try:
        alerts.process_log(log)
    except Exception:
        logging.getLogger("modoboa.audit").error(
            "Alert processing failed", exc_info=True
        )


@receiver(core_signals.audit_event_created)
def check_alert_rules(sender, log, **kwargs):
    # The signal is sent inside the audited transaction: wait for its commit
    transaction.on_commit(lambda: _safe_process(log))
