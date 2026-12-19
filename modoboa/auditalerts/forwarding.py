"""Forward audit entries to syslog and/or a webhook (as background jobs)."""

import hashlib
import hmac
import json
import logging
import logging.handlers
import socket
import urllib.request

import django_rq
from rq import Retry

from django.core.serializers.json import DjangoJSONEncoder

from modoboa.parameters import tools as param_tools

logger = logging.getLogger("modoboa.audit")

APP = "auditalerts"
WEBHOOK_TIMEOUT = 10
# No interval: timed retries need the RQ scheduler, which the workers may not run
WEBHOOK_RETRY = Retry(max=3)


def _param(name):
    return param_tools.get_global_parameter(name, app=APP)


def build_payload(log) -> dict:
    """The audit entry as a plain dictionary (JSON friendly)."""
    return {
        "id": log.pk,
        "date": log.date_created.isoformat(),
        "action": log.action,
        "level": log.level,
        "message": log.message,
        "actor": log.actor_name,
        "ip_address": log.ip_address,
        "object": log.object_repr,
        "domain": log.domain,
        "extra": log.extra,
    }


def parse_syslog_address(value: str):
    """A unix socket path, or host:port (port 514 when missing)."""
    value = value.strip()
    if value.startswith("/"):
        return value
    host, _sep, port = value.rpartition(":")
    if not host:
        return value, 514
    return host, int(port)


def forward_syslog(payload: dict, address: str, protocol: str) -> None:
    """Send one entry to a syslog server (job)."""
    target = parse_syslog_address(address)
    socktype = socket.SOCK_STREAM if protocol == "tcp" else socket.SOCK_DGRAM
    handler = logging.handlers.SysLogHandler(
        address=target,
        facility=logging.handlers.SysLogHandler.LOG_AUTH,
        socktype=socktype,
    )
    try:
        record = logging.LogRecord(
            "modoboa-audit", logging.INFO, "", 0,
            "%s", (json.dumps(payload, cls=DjangoJSONEncoder),), None,
        )
        handler.setFormatter(logging.Formatter("modoboa-audit: %(message)s"))
        handler.handle(record)
        handler.flush()
    finally:
        handler.close()


def sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def forward_webhook(payload: dict, url: str, secret: str) -> None:
    """POST one entry to a webhook (job). Raises on failure so RQ retries."""
    body = json.dumps(payload, cls=DjangoJSONEncoder).encode()
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Modoboa-audit",
        "X-Modoboa-Event": payload["action"],
    }
    if secret:
        headers["X-Modoboa-Signature"] = sign(body, secret)
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=WEBHOOK_TIMEOUT) as response:  # noqa: S310
        if response.status >= 300:
            raise RuntimeError(f"Webhook answered {response.status}")


def forward(log) -> None:
    """Queue the forwarding of a new audit entry, as configured."""
    syslog = _param("forward_syslog")
    webhook = _param("forward_webhook") and _param("webhook_url")
    if not (syslog or webhook):
        return
    payload = build_payload(log)
    queue = django_rq.get_queue("modoboa")
    if syslog:
        queue.enqueue(
            forward_syslog, payload, _param("syslog_address"), _param("syslog_protocol")
        )
    if webhook:
        queue.enqueue(
            forward_webhook,
            payload,
            _param("webhook_url"),
            _param("webhook_secret"),
            retry=WEBHOOK_RETRY,
        )
