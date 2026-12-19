"""API v2 tests."""

import os

from dateutil.relativedelta import relativedelta

from django.urls import reverse
from django.utils import timezone

from modoboa.core import models as core_models
from modoboa.admin import factories as admin_factories, models
from modoboa.lib.tests import ModoAPITestCase
from modoboa.maillog import factories


class StatisticsViewSetTestCase(ModoAPITestCase):

    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        """Create test data."""
        super().setUpTestData()
        admin_factories.populate_database()

    def test_list(self):
        url = reverse("v2:statistics-list")
        resp = self.client.get(url + "?gset=mailtraffic&period=day")
        self.assertEqual(resp.status_code, 200)

        self.set_global_parameter("greylist", True)
        resp = self.client.get(url + "?gset=mailtraffic&period=day")
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get(url + "?gset=mailtraffic&period=custom&start=2021-05-01")
        self.assertEqual(resp.status_code, 400)

        resp = self.client.get(
            url + "?gset=mailtraffic&period=custom&start=2021-05-01&end=2021-05-02"
        )
        self.assertEqual(resp.status_code, 200)

    def test_list_as_domain_admin(self):
        account = core_models.User.objects.get(username="admin@test.com")
        self.authenticate_user(account)
        url = reverse("v2:statistics-list")
        resp = self.client.get(
            url + "?gset=mailtraffic&period=day&searchquery=test.com"
        )
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get(url + "?gset=mailtraffic&period=day")
        self.assertEqual(resp.status_code, 200)

        resp = self.client.get(
            url + "?gset=mailtraffic&period=day&searchquery=test2.com"
        )
        self.assertEqual(resp.status_code, 403)


class MaillogGlobalParametersTestCase(ModoAPITestCase):
    """Global maillog parameter validation."""

    def test_rrd_rootdir(self):
        url = reverse("v2:parameter-global-detail", args=["maillog"])
        data = {
            "logfile": "/var/log/mail.log",
            "rrd_rootdir": os.path.join(self.workdir, "missing"),
            "greylist": False,
            "enable_domain_limits": False,
        }
        resp = self.client.put(url, data, format="json")
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json()["rrd_rootdir"], ["Directory not found."])

        data["rrd_rootdir"] = self.workdir
        resp = self.client.put(url, data, format="json")
        self.assertEqual(resp.status_code, 200)


class MaillogViewSetTestCase(ModoAPITestCase):

    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        """Create test data."""
        super().setUpTestData()
        admin_factories.populate_database()
        domain = models.Domain.objects.get(name="test.com")
        factories.MaillogFactory(from_domain=domain)
        factories.MaillogFactory(
            to_domain=domain,
            status="received",
            date=timezone.now() + relativedelta(days=1),
        )
        factories.MaillogFactory(date=timezone.now() + relativedelta(days=2))
        factories.MaillogFactory(date=timezone.now() + relativedelta(days=3))

    def test_list(self):
        url = reverse("v2:maillog-list")
        resp = self.client.get(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 4)

    def test_search_by_size(self):
        """Size terms filter on the message size, the rest is a text search."""
        domain = models.Domain.objects.get(name="test.com")
        factories.MaillogFactory(
            from_domain=domain, sender="big@test.com", size=6 * 1024 * 1024
        )
        factories.MaillogFactory(
            from_domain=domain, sender="mid@test.com", size=2 * 1024 * 1024
        )
        url = reverse("v2:maillog-list")

        resp = self.client.get(url, {"search": "size>5m"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual([m["sender"] for m in resp.json()["results"]], ["big@test.com"])

        resp = self.client.get(url, {"search": "size > 1 MB size<=2m"})
        self.assertEqual([m["sender"] for m in resp.json()["results"]], ["mid@test.com"])

        resp = self.client.get(url, {"search": "size>1m big@test.com"})
        self.assertEqual([m["sender"] for m in resp.json()["results"]], ["big@test.com"])

        resp = self.client.get(url, {"search": "size>1m mid@test.com big@test.com"})
        self.assertEqual(resp.json()["count"], 0)  # every word must match

        resp = self.client.get(url, {"search": "size<1k"})
        self.assertEqual(resp.json()["count"], 4)  # the four 100-byte messages

        resp = self.client.get(url, {"ordering": "-size", "search": "size>1m"})
        self.assertEqual(
            [m["sender"] for m in resp.json()["results"]],
            ["big@test.com", "mid@test.com"],
        )
