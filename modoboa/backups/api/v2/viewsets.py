"""Backup status viewsets (super administrators only)."""

from django.db.models import Prefetch

from drf_spectacular.utils import extend_schema
from rest_framework import filters, permissions, response, viewsets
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


class BackupRunViewSet(GetThrottleViewsetMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only access to reported backup runs."""

    permission_classes = (IsSuperUser,)
    pagination_class = pagination.CustomPageNumberPagination
    filter_backends = [filters.OrderingFilter]
    ordering = ["-started"]
    ordering_fields = ["started", "category", "status"]

    def get_queryset(self):
        qset = models.BackupRun.objects.all()
        category = self.request.query_params.get("category")
        if category:
            qset = qset.filter(category=category)
        status = self.request.query_params.get("status")
        if status:
            qset = qset.filter(status=status)
        if self.action == "retrieve":
            qset = qset.prefetch_related(
                Prefetch("items", queryset=models.BackupItem.objects.order_by("name"))
            )
        return qset

    def get_serializer_class(self):
        if self.action == "retrieve":
            return serializers.BackupRunDetailSerializer
        return serializers.BackupRunSerializer

    @extend_schema(responses={200: serializers.CategorySummarySerializer(many=True)})
    @action(methods=["get"], detail=False)
    def summary(self, request, **kwargs):
        """State of every backup category, with last run and last success."""
        data = serializers.CategorySummarySerializer(
            lib.overall_summary(), many=True
        ).data
        return response.Response(data)
