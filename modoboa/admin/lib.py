"""Internal library for admin."""

import csv
import io
import ipaddress
import logging
import random
import string
from itertools import chain

import dns.exception
import dns.name
import dns.resolver
from dns.name import IDNA_2008_UTS_46

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.encoding import smart_str
from django.utils.translation import gettext as _

from django.contrib.auth import password_validation
from django.contrib.contenttypes.models import ContentType

from reversion import revisions as reversion

from modoboa.core import signals as core_signals
from modoboa.core.models import User
from modoboa.lib.exceptions import Conflict, ModoboaException, PermDeniedException
from modoboa.parameters import tools as param_tools

from . import signals
from .models import Alias, AliasRecipient, Domain, DomainAlias


def get_identities(
    user: User,
    searchquery: str | None = None,
    idtfilter: str | None = None,
    grpfilter: str | None = None,
) -> chain:
    """Return all the identities owned by a user.

    :param user: the desired user
    :param str searchquery: search pattern
    :param list idtfilter: identity type filters
    :param list grpfilter: group names filters
    :return: a queryset
    """
    accounts = []
    if idtfilter is None or not idtfilter or idtfilter == "account":
        ids = user.objectaccess_set.filter(
            content_type=ContentType.objects.get_for_model(user)
        ).values_list("object_id", flat=True)
        q = Q(pk__in=ids)
        if searchquery is not None:
            q &= Q(username__icontains=searchquery) | Q(email__icontains=searchquery)
        if grpfilter is not None and grpfilter:
            if grpfilter == "SuperAdmins":
                q &= Q(is_superuser=True)
            else:
                q &= Q(groups__name=grpfilter)
        accounts = User.objects.filter(q).prefetch_related("groups")

    aliases = []
    if (
        idtfilter is None
        or not idtfilter
        or (idtfilter in ["alias", "forward", "dlist"])
    ):
        alct = ContentType.objects.get_for_model(Alias)
        ids = user.objectaccess_set.filter(content_type=alct).values_list(
            "object_id", flat=True
        )
        q = Q(pk__in=ids, internal=False)
        if searchquery is not None:
            q &= Q(address__icontains=searchquery) | Q(
                domain__name__icontains=searchquery
            )
        aliases = Alias.objects.select_related("domain").filter(q)
        if idtfilter is not None and idtfilter:
            aliases = [al for al in aliases if al.type == idtfilter]
    return chain(accounts, aliases)


def get_account_badges() -> list[dict]:
    """Return the badges plugins give to accounts (see the signal)."""
    badges = {}
    for _receiver, items in signals.extra_account_badges.send(sender=None):
        for badge in items or []:
            # The name identifies the badge in ?badge=: the first one wins
            badges.setdefault(badge["name"], badge)
    return list(badges.values())


def get_account_locked_fields(account) -> list[str]:
    """Return the fields plugins lock for an account (see the signal)."""
    fields = set()
    for _receiver, names in signals.extra_account_locked_fields.send(
        sender=None, account=account
    ):
        fields.update(names or [])
    return sorted(fields)


def get_domains(user, domfilter=None, searchquery=None, **extrafilters):
    """Return all the domains the user can access.

    :param ``User`` user: user object
    :param str searchquery: filter
    :rtype: list
    :return: a list of domains and/or relay domains
    """
    domains = Domain.objects.get_for_admin(user).prefetch_related("domainalias_set")
    if domfilter:
        domains = domains.filter(type=domfilter)
    if searchquery is not None:
        q = Q(name__contains=searchquery)
        q |= Q(domainalias__name__contains=searchquery)
        domains = domains.filter(q).distinct()
    results = signals.extra_domain_qset_filters.send(
        sender="get_domains", domfilter=domfilter, extrafilters=extrafilters
    )
    if results:
        qset_filters = {}
        for result in results:
            qset_filters.update(result[1])
        domains = domains.filter(**qset_filters)
    return domains


def check_if_domain_exists(name, dtypes):
    """Check if a domain already exists.

    We not only look for domains, we also look for every object that
    could conflict with a domain (domain alias, etc.)

    """
    for dtype, label in dtypes:
        if dtype.objects.filter(name=name).exists():
            return label
    return None


def rename_account_of_mailbox(mailbox, old_address: str) -> bool:
    """Make the username and email of an account follow its mailbox."""
    user = mailbox.user
    fields = [
        field
        for field in ("username", "email")
        if getattr(user, field).lower() == old_address.lower()
    ]
    for field in fields:
        setattr(user, field, mailbox.full_address)
    if fields:
        user.save(update_fields=fields)
    return bool(fields)


def get_domainalias_internal_aliases(name):
    """Return the internal aliases generated for a domain alias name."""
    return Alias.objects.filter(address=f"@{name}", internal=True, domain__isnull=True)


def create_domainalias_internal_alias(name, target_name):
    """Create the internal alias routing a domain alias to its target."""
    alias = Alias.objects.create(address=f"@{name}", enabled=True, internal=True)
    AliasRecipient.objects.create(address=f"@{target_name}", alias=alias)
    return alias


def find_domainalias_inconsistencies():
    """Find inconsistencies between domains, domain aliases and their routes.

    They can have been introduced by previous versions.

    :return: a tuple (collisions, orphans, wrong_routes): names of domain
             aliases also used by a domain, names of internal aliases
             matching no valid domain alias, and a dict mapping valid
             domain alias names whose internal alias is missing or wrong to
             their target name
    """
    domain_names = set(Domain.objects.values_list("name", flat=True))
    targets = dict(DomainAlias.objects.values_list("name", "target__name"))
    routes = {}
    qset = Alias.objects.filter(
        address__startswith="@", internal=True, domain__isnull=True
    ).values_list("address", "aliasrecipient__address")
    for address, recipient in qset:
        routes.setdefault(address[1:], set()).add(recipient)
    collisions = domain_names & set(targets)
    orphans = {name for name in routes if name not in targets or name in domain_names}
    wrong_routes = {
        name: target
        for name, target in targets.items()
        if name not in domain_names and routes.get(name) != {f"@{target}"}
    }
    return collisions, orphans, wrong_routes


def import_domain(user, row, formopts):
    """Specific code for domains import"""
    if not user.has_perm("admin.add_domain"):
        raise PermDeniedException(_("You are not allowed to import domains"))
    core_signals.can_create_object.send(sender="import", context=user, klass=Domain)
    dom = Domain()
    dom.from_csv(user, row)


def import_domainalias(user, row, formopts):
    """Specific code for domain aliases import"""
    if not user.has_perm("admin.add_domainalias"):
        raise PermDeniedException(_("You are not allowed to import domain aliases."))
    core_signals.can_create_object.send(
        sender="import", context=user, klass=DomainAlias
    )
    domalias = DomainAlias()
    domalias.from_csv(user, row)


def import_account(user, row, formopts):
    """Specific code for accounts import"""
    account = User()
    account.from_csv(user, row, formopts["crypt_passwords"])


def _import_alias(user, row, **kwargs):
    """Specific code for aliases import"""
    alias = Alias()
    alias.from_csv(user, row, **kwargs)


def import_alias(user, row, formopts):
    _import_alias(user, row, expected_elements=4, formopts=formopts)


def import_forward(user, row, formopts):
    _import_alias(user, row, expected_elements=4, formopts=formopts)


def import_dlist(user, row, formopts):
    _import_alias(user, row, formopts=formopts)


def get_dns_resolver():
    """Return a DNS resolver object."""
    dns_server = param_tools.get_global_parameter("custom_dns_server")
    if dns_server:
        resolver = dns.resolver.Resolver()
        resolver.nameservers = [dns_server]
    else:
        resolver = dns.resolver
    return resolver


def get_authoritative_server(domain, resolver=None):
    if not resolver:
        resolver = get_dns_resolver()

    dnsname = dns.name.from_text(domain)

    while True:
        try:
            answers = resolver.resolve(dnsname, "NS")
            if answers:
                first_answer = answers[0]
                if hasattr(first_answer, "target"):
                    return str(first_answer.target)
                if hasattr(first_answer, "address"):
                    return str(first_answer.address)
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
            dnsname = dnsname.parent()
        else:
            dnsname = dnsname.parent()


def get_authoritative_ip(domain, resolver=None):
    dnsserver_name = get_authoritative_server(domain, resolver=resolver)
    if not resolver:
        resolver = get_dns_resolver()
    answer = resolver.resolve(dnsserver_name)
    if answer:
        return answer[0].address
    return None


# Largest UDP answer we ask the name servers to send. Without EDNS they are
# limited to 512 bytes, and a 4096 bits DKIM key does not fit: the answer is
# truncated and has to be asked again over TCP, a second chance to fail.
EDNS_PAYLOAD = 1232
# Seconds. dnspython's defaults (2 and 5) leave no room for a second server.
DNS_TIMEOUT = 3.0
DNS_LIFETIME = 12.0


class DNSLookupError(Exception):
    """A DNS lookup could not be completed (timeout, unreachable servers...).

    This is not the same as "the record does not exist": a caller that stores
    results must keep what it had instead of treating it as a missing record.
    """


def get_authoritative_ips(domain, resolver=None):
    """Return the addresses of all the name servers of the zone of domain.

    Servers whose address cannot be found are skipped. The result is empty if
    no server could be found at all.
    """
    if not resolver:
        resolver = get_dns_resolver()

    dnsname = dns.name.from_text(domain)
    targets = []
    while True:
        try:
            answers = resolver.resolve(dnsname, "NS")
        except (dns.resolver.NoAnswer, dns.resolver.NXDOMAIN):
            answers = None
        except dns.exception.DNSException:
            # Timeout, SERVFAIL...: let the caller fall back to its resolver
            return []
        if answers:
            for answer in answers:
                if hasattr(answer, "target"):
                    targets.append(str(answer.target))
                elif hasattr(answer, "address"):
                    targets.append(str(answer.address))
            if targets:
                break
        try:
            dnsname = dnsname.parent()
        except dns.name.NoParent:
            return []

    ips = []
    for target in targets:
        try:
            answer = resolver.resolve(target)
        except dns.exception.DNSException:
            continue
        if answer:
            ips.append(answer[0].address)
    return ips


def get_authoritative_resolver(domain, resolver=None):
    dnsserver_ips = get_authoritative_ips(domain, resolver=resolver)
    if dnsserver_ips:
        # All the servers: the resolver goes on with the next one when a
        # server does not answer.
        resolver = dns.resolver.Resolver()
        resolver.nameservers = dnsserver_ips
        resolver.timeout = DNS_TIMEOUT
        resolver.lifetime = DNS_LIFETIME
        resolver.use_edns(0, 0, EDNS_PAYLOAD)
    else:
        resolver = get_dns_resolver()
    return resolver


def get_dns_records(name, typ, resolver=None, strict=False):
    """Retrieve DNS records for given name and type.

    Return None if there is no such record. When the lookup itself fails
    (timeout, no working server), return None as well, or raise DNSLookupError
    if strict is True. The authoritative servers are tried first, then the
    default resolver.
    """
    logger = logging.getLogger("modoboa.dns")

    try:
        resolvers = [get_authoritative_resolver(name, resolver=resolver)]
    except dns.exception.DNSException:
        resolvers = []
    resolvers.append(get_dns_resolver())

    failure = None
    for current in resolvers:
        try:
            dns_answers = current.resolve(name, typ, search=True)
        except dns.resolver.NXDOMAIN as e:
            logger.error(_("No DNS record found for %s") % name, exc_info=e)
            return None
        except dns.resolver.NoAnswer as e:
            logger.error(
                _("No %(type)s record for %(name)s") % {"type": typ, "name": name},
                exc_info=e,
            )
            return None
        except dns.name.NameTooLong as e:
            logger.error(_("DNS name is too long: {}".format(name)), exc_info=e)
            return None
        except (dns.exception.DNSException, OSError) as e:
            # Try the next resolver; only the last failure is reported
            failure = e
        else:
            return dns_answers

    if isinstance(failure, dns.resolver.NoNameservers):
        logger.error(_("No working name servers found"), exc_info=failure)
    elif isinstance(failure, dns.resolver.Timeout):
        logger.warning(
            _("DNS resolution timeout, unable to query %s at the moment") % name,
            exc_info=failure,
        )
    elif failure is not None:
        logger.warning(_("DNS lookup of %s failed") % name, exc_info=failure)
    if strict and failure is not None:
        raise DNSLookupError(f"{typ} lookup of {name} failed: {failure!r}")
    return None


def get_domain_mx_list(domain, strict=False):
    """Return a list of MX IP address for domain.

    With strict, raise DNSLookupError when a lookup fails, rather than
    returning a shorter list.
    """
    result = []
    logger = logging.getLogger("modoboa.dns")
    resolver = get_dns_resolver()
    dns_answers = get_dns_records(domain, "MX", resolver, strict=strict)
    if dns_answers is None:
        return result
    for dns_answer in dns_answers:
        mx_domain = dns_answer.exchange.to_unicode(
            omit_final_dot=True, idna_codec=IDNA_2008_UTS_46
        )
        rtypes = ["A"]
        if param_tools.get_global_parameter("enable_ipv6_mx_checks", app="admin"):
            rtypes.append("AAAA")
        for rtype in rtypes:
            ip_answers = get_dns_records(mx_domain, rtype, resolver, strict=strict)
            if not ip_answers:
                continue
            for ip_answer in ip_answers:
                try:
                    address_smart = smart_str(ip_answer.address)
                    mx_ip = ipaddress.ip_address(address_smart)
                except ValueError as e:
                    logger.warning(
                        _("Invalid IP address format for " "{domain}; {addr}").format(
                            domain=mx_domain, addr=smart_str(ip_answer.address)
                        ),
                        exc_info=e,
                    )
                else:
                    result.append((mx_domain, mx_ip))
    return result


def domain_has_authorized_mx(name):
    """Check if domain has authorized mx record at least."""
    valid_mxs = param_tools.get_global_parameter("valid_mxs")
    valid_mxs = [
        ipaddress.ip_network(smart_str(v.strip()))
        for v in valid_mxs.split()
        if v.strip()
    ]
    domain_mxs = get_domain_mx_list(name)
    for _mx_addr, mx_ip_addr in domain_mxs:
        for subnet in valid_mxs:
            if mx_ip_addr in subnet:
                return True
    return False


def make_password():
    """Create a random password that satisfies the password policy."""
    from modoboa.core import password_policy

    password_length = max(
        int(param_tools.get_global_parameter("random_password_length", app="core")),
        password_policy.get("password_min_length"),
    )
    allow_special_characters = bool(
        param_tools.get_global_parameter("allow_special_characters", app="core")
    ) or password_policy.get("password_require_special")
    for _i in range(10):  # limit tries
        all_possible_chars = ""
        possible_chars_types = [
            string.ascii_lowercase,
            string.ascii_uppercase,
            string.digits,
        ]
        certain_chars = ""
        if allow_special_characters:  # add special characters in random passwd
            possible_chars_types.append(password_policy.SPECIAL_CHARACTERS)
        # make it so there is always one character of each type in password
        # and then will randomize their placement
        for possible_chars in possible_chars_types:
            all_possible_chars += possible_chars
            certain_chars += random.SystemRandom().choice(possible_chars)
        chars = [
            random.SystemRandom().choice(all_possible_chars)
            for _ in range(password_length - len(possible_chars_types))
        ] + list(certain_chars)
        random.SystemRandom().shuffle(chars)
        password = "".join(chars)
        try:
            password_validation.validate_password(password)
        except ValidationError:
            continue
        return password


@reversion.create_revision()
def import_data(user, file_object, options: dict):
    """Generic import function

    As the process of importing data from a CSV file is the same
    whatever the type, we do a maximum of the work here.
    """
    try:
        infile = io.TextIOWrapper(file_object.file, encoding="utf8")
        reader = csv.reader(infile, delimiter=options["sepchar"])
    except csv.Error as inst:
        error = str(inst)
    else:
        try:
            cpt = 0
            for row in reader:
                if not row:
                    continue
                fct = signals.import_object.send(
                    sender="importdata", objtype=row[0].strip()
                )
                fct = [func for x_, func in fct if func is not None]
                if not fct:
                    continue
                fct = fct[0]
                with transaction.atomic():
                    try:
                        fct(user, row, options)
                    except Conflict:
                        if options["continue_if_exists"]:
                            continue
                        raise Conflict(
                            _("Object already exists: %s")
                            % options["sepchar"].join(row[:2])
                        ) from None
                cpt += 1
            msg = _("%d objects imported successfully") % cpt
            return True, msg
        except ModoboaException as e:
            error = str(e)
    return False, error
