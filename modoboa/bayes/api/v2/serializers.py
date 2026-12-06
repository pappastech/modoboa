"""Bayes training serializers."""

from rest_framework import serializers

from modoboa.admin import models as admin_models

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


class TrustedSourceSerializer(serializers.ModelSerializer):
    """A trusted domain or mailbox. Written as {"kind": ..., "name": ...}."""

    kind = serializers.ChoiceField(choices=["domain", "mailbox"])
    name = serializers.CharField(max_length=320)

    class Meta:
        model = models.TrustedSource
        fields = ("id", "kind", "name", "created")
        read_only_fields = ("id", "created")

    def to_representation(self, instance):
        return {
            "id": instance.pk,
            "kind": instance.kind,
            "name": instance.name,
            "created": serializers.DateTimeField().to_representation(instance.created),
        }

    def validate(self, attrs):
        kind, name = attrs["kind"], attrs["name"].strip().lower()
        if kind == "domain":
            domain = admin_models.Domain.objects.filter(name=name).first()
            if domain is None:
                raise serializers.ValidationError({"name": "Unknown domain."})
            if models.TrustedSource.objects.filter(domain=domain).exists():
                raise serializers.ValidationError({"name": "Already trusted."})
            return {"domain": domain}
        local, _, host = name.partition("@")
        mailbox = admin_models.Mailbox.objects.filter(
            address=local, domain__name=host
        ).first() if host else None
        if mailbox is None:
            raise serializers.ValidationError({"name": "Unknown mailbox."})
        if models.TrustedSource.objects.filter(mailbox=mailbox).exists():
            raise serializers.ValidationError({"name": "Already trusted."})
        return {"mailbox": mailbox}
