"""Audit alerts: email notifications for important audit events."""

from django.apps import AppConfig
from django.utils.translation import gettext


def load_settings():
    from modoboa.parameters import tools as param_tools

    from .settings_def import build_serializer, build_struct

    param_tools.registry.add(
        "global",
        "auditalerts",
        gettext("Audit alerts"),
        build_struct(),
        build_serializer(),
    )


class AuditAlertsConfig(AppConfig):
    name = "modoboa.auditalerts"
    verbose_name = "Audit alerts"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        load_settings()
        from . import handlers  # noqa
