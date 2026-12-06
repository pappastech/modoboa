"""Bayes training viewsets (super administrators only)."""

from django.db.models import Prefetch

from drf_spectacular.utils import extend_schema
from rest_framework import filters, mixins, permissions, response, viewsets
from rest_framework.decorators import action

from modoboa.lib import pagination
from modoboa.lib.throttle import GetThrottleViewsetMixin

from ... import lib, models
from . import serializers


class IsSuperUser(permissions.BasePermission):
    """Allow access to super administrators only."""

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_superuser)


class BayesRunViewSet(GetThrottleViewsetMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only access to reported Bayes training runs."""

    permission_classes = (IsSuperUser,)
    pagination_class = pagination.CustomPageNumberPagination
    filter_backends = [filters.OrderingFilter]
    ordering = ["-started"]
    ordering_fields = ["started", "mode", "status"]

    def get_queryset(self):
        qset = models.BayesRun.objects.all()
        for param in ("mode", "status"):
            value = self.request.query_params.get(param)
            if value:
                qset = qset.filter(**{param: value})
        if self.action == "retrieve":
            qset = qset.prefetch_related(
                Prefetch("users", queryset=models.BayesUserStat.objects.order_by("user"))
            )
        return qset

    def get_serializer_class(self):
        if self.action == "retrieve":
            return serializers.BayesRunDetailSerializer
        return serializers.BayesRunSerializer

    @extend_schema(responses={200: serializers.BayesSummarySerializer})
    @action(methods=["get"], detail=False)
    def summary(self, request, **kwargs):
        """State of the batch, with the last run and the last learning run."""
        return response.Response(serializers.BayesSummarySerializer(lib.overall_summary()).data)


class TrustedSourceViewSet(
    GetThrottleViewsetMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Domains and mailboxes whose mail may train the Bayes database."""

    permission_classes = (IsSuperUser,)
    serializer_class = serializers.TrustedSourceSerializer
    pagination_class = None

    def get_queryset(self):
        return models.TrustedSource.objects.select_related("domain", "mailbox__domain")
