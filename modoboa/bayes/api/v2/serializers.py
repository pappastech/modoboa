"""Bayes training serializers."""

from rest_framework import serializers

from ... import models


class BayesUserStatSerializer(serializers.ModelSerializer):
    """Per-mailbox counts of a run."""

    class Meta:
        model = models.BayesUserStat
        fields = ("id", "user", "spam_candidates", "ham_candidates",
                  "spam_selected", "ham_selected")


class BayesRunSerializer(serializers.ModelSerializer):
    """A run, without per-mailbox details."""

    duration_seconds = serializers.IntegerField(read_only=True)

    class Meta:
        model = models.BayesRun
        fields = (
            "id", "uid", "host", "mode", "status", "started", "finished",
            "duration_seconds", "message",
            "spam_before", "ham_before", "tokens_before",
            "spam_after", "ham_after", "tokens_after",
            "spam_candidates", "ham_candidates", "spam_selected", "ham_selected",
            "spam_learned", "ham_learned",
        )


class BayesRunDetailSerializer(BayesRunSerializer):
    """A run with per-mailbox counts and the settings it used."""

    users = BayesUserStatSerializer(many=True, read_only=True)

    class Meta(BayesRunSerializer.Meta):
        fields = BayesRunSerializer.Meta.fields + ("settings", "users")


class BayesSummarySerializer(serializers.Serializer):
    """Overall state of the training batch."""

    state = serializers.ChoiceField(
        choices=["ok", "dry_run", "failing", "overdue", "never_ran"]
    )
    last_run = BayesRunSerializer(allow_null=True)
    last_live_run = BayesRunSerializer(allow_null=True)
