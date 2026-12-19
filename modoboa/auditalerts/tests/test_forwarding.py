"""Forwarding of audit entries."""

import hashlib
import hmac
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from django.urls import reverse

from modoboa.auditalerts import forwarding
from modoboa.core import models as core_models
from modoboa.auditalerts.tests.test_alerts import AlertTestCase


class ImmediateQueue:
    """Run jobs at once (a real queue needs Redis)."""

    calls = []

    def enqueue(self, func, *args, **kwargs):
        self.calls.append((func.__name__, kwargs))
        func(*args)


class Receiver(BaseHTTPRequestHandler):
    received = []
    status = 200

    def do_POST(self):  # noqa: N802
        length = int(self.headers["Content-Length"])
        Receiver.received.append((dict(self.headers), self.rfile.read(length)))
        self.send_response(Receiver.status)
        self.end_headers()

    def log_message(self, *args):
        pass


class ForwardingTestCase(AlertTestCase):

    def setUp(self):
        super().setUp()
        # No email in these tests
        self.set_global_parameter("recipients", "", app="auditalerts")
        ImmediateQueue.calls = []
        Receiver.received = []
        Receiver.status = 200
        patcher = mock.patch(
            "modoboa.auditalerts.forwarding.django_rq.get_queue",
            return_value=ImmediateQueue(),
        )
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_nothing_by_default(self):
        self.emit("core.login.failed", actor_name="bob", ip="10.0.0.9")
        self.assertEqual(ImmediateQueue.calls, [])

    def test_syslog(self):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind(("127.0.0.1", 0))
        sock.settimeout(5)
        self.addCleanup(sock.close)
        self.set_global_parameter("forward_syslog", True, app="auditalerts")
        self.set_global_parameter(
            "syslog_address", f"127.0.0.1:{sock.getsockname()[1]}", app="auditalerts"
        )
        self.emit("core.login.failed", actor_name="bob", ip="10.0.0.9")
        data = sock.recv(65535).decode()
        self.assertIn("modoboa-audit: {", data)
        payload = json.loads(data[data.index("{"):].rstrip("\x00"))
        self.assertEqual(payload["action"], "core.login.failed")
        self.assertEqual(payload["actor"], "bob")
        self.assertEqual(payload["ip_address"], "10.0.0.9")

    def serve(self):
        server = HTTPServer(("127.0.0.1", 0), Receiver)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_address[1]}/hook"

    def test_webhook_with_signature(self):
        url = self.serve()
        self.set_global_parameter("forward_webhook", True, app="auditalerts")
        self.set_global_parameter("webhook_url", url, app="auditalerts")
        self.set_global_parameter("webhook_secret", "s3cret", app="auditalerts")
        self.emit("admin.domain.deleted", actor_name="admin", domain="x.test")
        headers, body = Receiver.received[0]
        self.assertEqual(headers["X-Modoboa-Event"], "admin.domain.deleted")
        expected = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
        self.assertEqual(headers["X-Modoboa-Signature"], expected)
        self.assertEqual(json.loads(body)["domain"], "x.test")
        # Retries are requested for webhooks
        self.assertIsNotNone(ImmediateQueue.calls[0][1]["retry"])

    def test_webhook_without_secret_has_no_signature(self):
        url = self.serve()
        self.set_global_parameter("forward_webhook", True, app="auditalerts")
        self.set_global_parameter("webhook_url", url, app="auditalerts")
        self.emit("admin.domain.deleted", actor_name="admin")
        self.assertNotIn("X-Modoboa-Signature", Receiver.received[0][0])

    def test_webhook_failure_raises_for_retry(self):
        url = self.serve()
        Receiver.status = 500
        with self.assertRaises(Exception):
            forwarding.forward_webhook({"action": "a"}, url, "")

    def test_forwarding_failure_does_not_break_the_action(self):
        self.set_global_parameter("forward_webhook", True, app="auditalerts")
        self.set_global_parameter("webhook_url", "http://127.0.0.1:1/x", app="auditalerts")
        # The job fails inside the (immediate) queue: logged, not raised
        self.emit("admin.domain.deleted", actor_name="admin")
        self.assertTrue(core_models.Log.objects.filter(action="admin.domain.deleted").exists())

    def test_settings_validation(self):
        url = reverse("v2:parameter-global-detail", args=["auditalerts"])
        data = self.client.get(url).json()["params"]
        for field, bad in (
            ("syslog_address", "host:notaport"),
            ("syslog_address", ""),
            ("webhook_url", "ftp://example.test"),
        ):
            resp = self.client.put(url, {**data, field: bad}, format="json")
            self.assertEqual(resp.status_code, 400, (field, bad))
        good = {**data, "syslog_address": "/dev/log", "webhook_url": "https://example.test/h"}
        self.assertEqual(self.client.put(url, good, format="json").status_code, 200)

    def test_parse_syslog_address(self):
        self.assertEqual(forwarding.parse_syslog_address("logs.test:1514"), ("logs.test", 1514))
        self.assertEqual(forwarding.parse_syslog_address("logs.test"), ("logs.test", 514))
        self.assertEqual(forwarding.parse_syslog_address("/dev/log"), "/dev/log")
