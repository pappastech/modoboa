"""App related tests."""

import datetime
from unittest import mock

import dns.exception
import dns.name
import dns.resolver

from django.test import SimpleTestCase
from django.utils import timezone

from dns.rdtypes.ANY.TXT import TXT

from modoboa.admin import factories as admin_factories
from modoboa.admin import lib as admin_lib
from modoboa.admin import models as admin_models
from modoboa.lib.tests import ModoTestCase

from . import factories
from . import lib
from . import models


BAD_SPF_RECORDS = [
    ("a mx ~all", "Not an SPF record"),
    ("v=spf1 toto ~all", "Unknown mechanism toto"),
    ("v=spf1 ip4 -all", "Wrong ip4 mechanism syntax"),
    ("v=spf1 +ip4:1.1.1. +all", "Wrong IPv4 address format"),
    ("v=spf1 ip6 ~all", "Wrong ip6 mechanism syntax"),
    ("v=spf1 +ip6:x:: +all", "Wrong IPv6 address format"),
    ("v=spf1 a|domain.com ~all", "Invalid syntax for a mechanism"),
    ("v=spf1 a:domain.com/TOTO", "Invalid mask found TOTO"),
    ("v=spf1 a/1000", "Invalid mask found 1000"),
    ("v=spf1 mx:domain.com/TOTO", "Invalid mask found TOTO"),
    ("v=spf1 mx/1000", "Invalid mask found 1000"),
    ("v=spf1 ptr|test.com", "Invalid syntax for ptr mechanism"),
    ("v=spf1 forward=test.com ~all", "Unknown modifier forward"),
    (
        "v=spf1 redirect=test.com redirect=test.com ~all",
        "Duplicate modifier redirect found",
    ),
    ("v=spf1", "No mechanism found"),
]

GOOD_SPF_RECORDS = [
    "v=spf1 mx",
    "v=spf1 a ~all",
    "v=spf1 ip4:1.2.3.4 -all",
    "v=spf1 ip4:1.2.3.4/16 -all",
    "v=spf1 ip6:fe80::9eb6:d0ff:fe8e:2807 -all",
    "v=spf1 ip6:fe80::9eb6:d0ff:fe8e:2807/64 -all",
    "v=spf1 a -all",
    "v=spf1 a:example.com -all",
    "v=spf1 a:mailers.example.com -all",
    "v=spf1 a/24 a:offsite.example.com/24 -all",
    "v=spf1 mx mx:deferrals.domain.com -all",
    "v=spf1 mx/24 mx:offsite.domain.com/24 -all",
    "v=spf1 ptr -all",
    "v=spf1 ptr:otherdomain.com -all",
    "v=spf1 exists:example.com -all",
    "v=spf1 include:example.com  -all",
    "v=spf1 ?include:example.com -all",
    "v=spf1 redirect=example.com",
    "v=spf1 exp=example.com",
]

BAD_DMARC_RECORDS = [
    ("", "Not a valid DMARC record"),
    ("v=DMARC1; test", "Invalid tag test"),
    ("v=DMARC1; test=toto", "Unknown tag test"),
    ("v=DMARC1; adkim=g", "Wrong value g for tag adkim"),
    ("v=DMARC1; rua=mail:toto@test.com", "Wrong value mail:toto@test.com for tag rua"),
    ("v=DMARC1; rf=afrf,toto", "Wrong value toto for tag rf"),
    ("v=DMARC1; ri=XXX", "Wrong value XXX for tag ri: not an integer"),
    ("v=DMARC1; pct=-1", "Wrong value -1 for tag pct: less than 0"),
    ("v=DMARC1; pct=1000", "Wrong value 1000 for tag pct: greater than 100"),
    ("v=DMARC1; pct=100", "Missing required p tag"),
]

GOOD_DMARC_RECORDS = [
    "v=DMARC1; p=reject;; pct=100",
    "v=DMARC1; p=quarantine; sp=none; adkim=s; aspf=s; "
    "rua=mailto:dmarc-aggrep@ngyn.org; ruf=mailto:toto@test.com!24m; "
    "rf=afrf; pct=100; ri=86400",
]

BAD_DKIM_RECORDS = [
    ("", "Not a valid DKIM record"),
    ("v=DKIM1; toto;p=XXX", "Invalid tag toto"),
    ("v=DKIM1;;k=rsa", "No key found in record"),
]


class LibTestCase(SimpleTestCase):
    """TestCase for library methods."""

    @mock.patch("modoboa.admin.lib.get_dns_records")
    def test_get_record_type_value(self, mock_get_dns_records):
        mock_get_dns_records.return_value = [
            TXT("IN", "TXT", ["v=spf1 mx -all"]),
            TXT("IN", "TXT", ["v=DKIM1 p=XXXXX", "YYYYY"]),
            TXT("IN", "TXT", ["v=DMARC1 p=reject"]),
        ]
        self.assertEqual(lib.get_spf_record("example.com"), "v=spf1 mx -all")
        self.assertEqual(
            lib.get_dkim_record("example.com", "mail"), "v=DKIM1 p=XXXXXYYYYY"
        )
        self.assertEqual(lib.get_dmarc_record("example.com"), "v=DMARC1 p=reject")

    def test_check_spf_syntax(self):
        for record in BAD_SPF_RECORDS:
            with self.assertRaises(lib.DNSSyntaxError) as ctx:
                lib.check_spf_syntax(record[0])
            self.assertEqual(str(ctx.exception), record[1])
        for record in GOOD_SPF_RECORDS:
            lib.check_spf_syntax(record)

    def test_check_dmarc_syntax(self):
        for record in BAD_DMARC_RECORDS:
            with self.assertRaises(lib.DNSSyntaxError) as ctx:
                lib.check_dmarc_syntax(record[0])
            self.assertEqual(str(ctx.exception), record[1])
        for record in GOOD_DMARC_RECORDS:
            lib.check_dmarc_syntax(record)

    def test_check_dkim_syntax(self):
        for record in BAD_DKIM_RECORDS:
            with self.assertRaises(lib.DNSSyntaxError) as ctx:
                lib.check_dkim_syntax(record[0])
            self.assertEqual(str(ctx.exception), record[1])
        key = lib.check_dkim_syntax("v=DKIM1;p=XXX123")
        self.assertEqual(key, "XXX123")


class DomainTestCase(ModoTestCase):

    def test_dns_global_status(self):
        admin_factories.MXRecordFactory.create(
            domain__name="test.com", name="mail.test.com", updated=timezone.now()
        )
        domain = admin_models.Domain.objects.get(name="test.com")
        self.assertEqual(domain.dns_global_status, "critical")

        factories.DNSRecordFactory.create(
            type="spf", value="v=SPF1 mx -all", is_valid=True, domain__name="test.com"
        )
        self.assertEqual(domain.dns_global_status, "critical")

        factories.DNSRecordFactory(
            type="dkim", value="12345", is_valid=True, domain__name="test.com"
        )
        self.assertEqual(domain.dns_global_status, "critical")

        factories.DNSRecordFactory(
            type="dmarc", value="XXX", is_valid=True, domain__name="test.com"
        )
        self.assertEqual(domain.dns_global_status, "critical")

        factories.DNSRecordFactory(
            type="autoconfig", value="1.2.3.4", is_valid=True, domain__name="test.com"
        )
        self.assertEqual(domain.dns_global_status, "critical")

        factories.DNSRecordFactory(
            type="autodiscover", value="1.2.3.4", is_valid=True, domain__name="test.com"
        )
        self.assertEqual(domain.dns_global_status, "ok")

    def test_dmarc_check_is_critical(self):
        admin_factories.MXRecordFactory.create(
            domain__name="test.com", name="mail.test.com", updated=timezone.now()
        )
        domain = admin_models.Domain.objects.get(name="test.com")
        # Isolate the DMARC check from the other ones.
        self.set_global_parameters(
            {
                "enable_mx_checks": False,
                "enable_spf_checks": False,
                "enable_dkim_checks": False,
                "enable_autoconfig_checks": False,
                "enable_dnsbl_checks": False,
            },
            app="admin",
        )

        # By default a missing DMARC record is considered critical.
        self.assertEqual(domain.dns_global_status, "critical")

        # When the check is not critical anymore, the domain is fine.
        self.set_global_parameter("dmarc_check_is_critical", False, app="admin")
        self.assertEqual(domain.dns_global_status, "ok")


class DNSLookupFailureTestCase(SimpleTestCase):
    """A failed lookup must not look like a missing record."""

    def fake_resolver(self, result):
        resolver = mock.MagicMock()
        if isinstance(result, Exception):
            resolver.resolve.side_effect = result
        else:
            resolver.resolve.return_value = result
        return resolver

    def lookup(self, authoritative, default, strict=False):
        with mock.patch.object(
            admin_lib, "get_authoritative_resolver", return_value=authoritative
        ), mock.patch.object(admin_lib, "get_dns_resolver", return_value=default):
            return admin_lib.get_dns_records("a.example.com", "TXT", strict=strict)

    def test_timeout_is_an_error_when_strict(self):
        timeout = dns.resolver.Timeout()
        auth = self.fake_resolver(timeout)
        default = self.fake_resolver(timeout)
        self.assertIsNone(self.lookup(auth, default))
        with self.assertRaises(admin_lib.DNSLookupError):
            self.lookup(auth, default, strict=True)

    def test_default_resolver_is_the_second_chance(self):
        answers = [TXT("IN", "TXT", ["v=DKIM1;p=X"])]
        auth = self.fake_resolver(dns.resolver.NoNameservers())
        default = self.fake_resolver(answers)
        self.assertEqual(self.lookup(auth, default, strict=True), answers)

    def test_missing_record_is_not_an_error(self):
        auth = self.fake_resolver(dns.resolver.NXDOMAIN())
        default = self.fake_resolver(dns.resolver.Timeout())
        # A definitive answer is final: the default resolver is not asked
        self.assertIsNone(self.lookup(auth, default, strict=True))
        default.resolve.assert_not_called()
        auth = self.fake_resolver(dns.resolver.NoAnswer())
        self.assertIsNone(self.lookup(auth, default, strict=True))

    def test_failure_to_find_the_servers_falls_back(self):
        answers = [TXT("IN", "TXT", ["v=DKIM1;p=X"])]
        default = self.fake_resolver(answers)
        with mock.patch.object(
            admin_lib, "get_authoritative_resolver", side_effect=dns.resolver.Timeout()
        ), mock.patch.object(admin_lib, "get_dns_resolver", return_value=default):
            self.assertEqual(
                admin_lib.get_dns_records("a.example.com", "TXT", strict=True), answers
            )

    def test_all_servers_and_edns(self):
        with mock.patch.object(
            admin_lib, "get_authoritative_ips", return_value=["192.0.2.1", "192.0.2.2"]
        ):
            resolver = admin_lib.get_authoritative_resolver("a.example.com")
        self.assertEqual(resolver.nameservers, ["192.0.2.1", "192.0.2.2"])
        # EDNS: a 4096 bits DKIM key fits in one UDP answer
        self.assertEqual(resolver.edns, 0)
        self.assertEqual(resolver.payload, admin_lib.EDNS_PAYLOAD)
        self.assertGreater(resolver.lifetime, 5)

    def test_authoritative_ips_skip_servers_without_address(self):
        def ns(target):
            return mock.Mock(target=dns.name.from_text(target))

        def resolve(name, *args, **kwargs):
            if args and args[0] == "NS":
                return [ns("ns1.example.com."), ns("ns2.example.com."), ns("ns3.example.com.")]
            if str(name) == "ns2.example.com.":
                raise dns.resolver.Timeout()
            return [mock.Mock(address=f"192.0.2.{str(name)[2]}")]

        resolver = mock.MagicMock()
        resolver.resolve.side_effect = resolve
        self.assertEqual(
            admin_lib.get_authoritative_ips("example.com", resolver=resolver),
            ["192.0.2.1", "192.0.2.3"],
        )

    def test_authoritative_ips_when_the_lookup_fails(self):
        resolver = self.fake_resolver(dns.resolver.Timeout())
        self.assertEqual(
            admin_lib.get_authoritative_ips("example.com", resolver=resolver), []
        )


class StoredDNSRecordTestCase(ModoTestCase):
    """The stored result survives a failed lookup."""

    @classmethod
    def setUpTestData(cls):  # NOQA:N802
        super().setUpTestData()
        cls.domain = admin_factories.DomainFactory(
            name="test.com", enable_dkim=True, dkim_key_selector="mx1"
        )

    def stored(self, **kwargs):
        defaults = {
            "domain": self.domain,
            "type": "dkim",
            "value": "v=DKIM1;p=OLD",
            "is_valid": True,
            "updated": timezone.now() - datetime.timedelta(hours=1),
        }
        defaults.update(kwargs)
        return factories.DNSRecordFactory(**defaults)

    def get(self, **patch):
        return models.DNSRecord.objects.get_or_create_for_domain(
            self.domain, "dkim", ttl=7200
        )

    def test_failed_lookup_keeps_the_previous_result(self):
        old = self.stored()
        with mock.patch(
            "modoboa.dnstools.lib.get_dkim_record",
            side_effect=admin_lib.DNSLookupError("timeout"),
        ):
            record = self.get()
        self.assertEqual(record.pk, old.pk)
        self.assertTrue(models.DNSRecord.objects.filter(pk=old.pk).exists())

    def test_failed_lookup_without_previous_result(self):
        with mock.patch(
            "modoboa.dnstools.lib.get_dkim_record",
            side_effect=admin_lib.DNSLookupError("timeout"),
        ):
            self.assertIsNone(self.get())
        self.assertFalse(models.DNSRecord.objects.filter(domain=self.domain).exists())

    def test_missing_record_removes_the_previous_result(self):
        self.stored()
        with mock.patch("modoboa.dnstools.lib.get_dkim_record", return_value=None):
            self.assertIsNone(self.get())
        self.assertFalse(models.DNSRecord.objects.filter(domain=self.domain).exists())

    def test_new_result_replaces_the_previous_one(self):
        old = self.stored()
        self.domain.dkim_public_key = "NEW"
        self.domain.save()
        with mock.patch(
            "modoboa.dnstools.lib.get_dkim_record", return_value="v=DKIM1;p=NEW"
        ):
            record = self.get()
        self.assertNotEqual(record.pk, old.pk)
        self.assertEqual(record.value, "v=DKIM1;p=NEW")
        self.assertTrue(record.is_valid)
        self.assertEqual(models.DNSRecord.objects.filter(domain=self.domain).count(), 1)

    def test_fresh_result_is_not_looked_up_again(self):
        old = self.stored(updated=timezone.now() + datetime.timedelta(hours=1))
        with mock.patch("modoboa.dnstools.lib.get_dkim_record") as lookup:
            record = self.get()
        lookup.assert_not_called()
        self.assertEqual(record.pk, old.pk)

