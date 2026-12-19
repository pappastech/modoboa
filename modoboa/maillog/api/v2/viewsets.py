"""App. related viewsets."""

import re
import time

from django.db.models import Q

from drf_spectacular.utils import extend_schema
from rest_framework import exceptions, filters, permissions, response, viewsets

from modoboa.admin import models as admin_models
from modoboa.lib import pagination
from modoboa.lib.throttle import GetThrottleViewsetMixin

from ... import models
from ... import signals
from . import serializers


class StatisticsViewSet(GetThrottleViewsetMixin, viewsets.ViewSet):
    """A viewset to provide extra route related to mail statistics."""

    permission_classes = (permissions.IsAuthenticated,)

    @extend_schema(
        parameters=[serializers.StatisticsInputSerializer],
        responses={200: serializers.StatisticsSerializer},
    )
    def list(self, request, **kwargs):
        serializer = serializers.StatisticsInputSerializer(data=request.GET)
        serializer.is_valid(raise_exception=True)
        graph_sets = {}
        for result in signals.get_graph_sets.send(sender="index", user=request.user):
            graph_sets.update(result[1])
        gset = serializer.validated_data["gset"]
        if gset not in graph_sets:
            raise exceptions.NotFound()
        fname = graph_sets[gset].get_file_name(
            request.user, serializer.validated_data.get("searchquery")
        )
        period = serializer.validated_data["period"]
        if period == "custom":
            start = int(time.mktime(serializer.validated_data["start"].timetuple()))
            end = int(time.mktime(serializer.validated_data["end"].timetuple()))
        else:
            end = int(time.mktime(time.localtime()))
            start = f"-1{period}"
        graphs = graph_sets[gset].export(
            fname, start, end, serializer.validated_data.get("graphic")
        )
        return response.Response({"graphs": graphs})


SIZE_TERM = re.compile(
    r"(?<!\S)size\s*(>=|<=|>|<|=|:)\s*(\d+(?:\.\d+)?)\s*([kmg]?)b?(?!\S)",
    re.IGNORECASE,
)
SIZE_UNITS = {"": 1, "k": 1024, "m": 1024**2, "g": 1024**3}
SIZE_LOOKUPS = {
    ">": "size__gt",
    ">=": "size__gte",
    "<": "size__lt",
    "<=": "size__lte",
    "=": "size",
    ":": "size",
}


class MaillogSearchFilter(filters.SearchFilter):
    """Text search plus size terms, like "size>5m" or "size<=200k".

    Units are k, m and g (powers of 1024), the size is the message size in
    bytes. Several size terms can be combined (e.g. "size>1m size<10m"); the
    rest of the search text is matched as usual.
    """

    def get_search_terms(self, request):
        """Return the words to match as text: everything except size terms."""
        text = request.query_params.get(self.search_param, "")
        text = SIZE_TERM.sub(" ", text).replace("\x00", "").replace(",", " ")
        return text.split()

    def filter_queryset(self, request, queryset, view):
        text = request.query_params.get(self.search_param, "")
        for operator, number, unit in SIZE_TERM.findall(text):
            value = int(float(number) * SIZE_UNITS[unit.lower()])
            queryset = queryset.filter(**{SIZE_LOOKUPS[operator]: value})
        return super().filter_queryset(request, queryset, view)


class MaillogViewSet(GetThrottleViewsetMixin, viewsets.ReadOnlyModelViewSet):
    """Simple viewset to access message log."""

    filter_backends = [filters.OrderingFilter, MaillogSearchFilter]
    ordering = ["-date"]
    ordering_fields = "__all__"
    pagination_class = pagination.CustomPageNumberPagination
    permission_classes = (permissions.IsAuthenticated,)
    search_fields = ["queue_id", "sender", "rcpt", "original_rcpt", "status"]
    serializer_class = serializers.MaillogSerializer

    def get_queryset(self):
        """Filter queryset based on current user."""
        domains = admin_models.Domain.objects.get_for_admin(self.request.user)
        return models.Maillog.objects.filter(
            Q(from_domain__in=domains) | Q(to_domain__in=domains)
        )
