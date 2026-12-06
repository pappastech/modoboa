"""Backup status serializers."""

from rest_framework import serializers

from ... import models


class BackupItemSerializer(serializers.ModelSerializer):
    """One file/object of a run."""

    class Meta:
        model = models.BackupItem
        fields = ("id", "name", "path", "size_bytes", "status", "message")


class BackupRunSerializer(serializers.ModelSerializer):
    """A run, without its items (see BackupRunDetailSerializer)."""

    duration_seconds = serializers.IntegerField(read_only=True)
    total_size = serializers.IntegerField(read_only=True)

    class Meta:
        model = models.BackupRun
        fields = (
            "id",
            "uid",
            "host",
            "category",
            "status",
            "started",
            "finished",
            "duration_seconds",
            "every_days",
            "keep_days",
            "message",
            "total_size",
        )


class BackupRunDetailSerializer(BackupRunSerializer):
    """A run with its items."""

    items = BackupItemSerializer(many=True, read_only=True)

    class Meta(BackupRunSerializer.Meta):
        fields = BackupRunSerializer.Meta.fields + ("items",)


class CategorySummarySerializer(serializers.Serializer):
    """Overall state of one backup category."""

    category = serializers.CharField()
    state = serializers.ChoiceField(
        choices=["ok", "failing", "overdue", "never_succeeded"]
    )
    every_days = serializers.IntegerField(allow_null=True)
    last_run = BackupRunSerializer(allow_null=True)
    last_success = BackupRunSerializer(allow_null=True)
