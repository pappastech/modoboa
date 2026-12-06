"""AppConfig for backups."""

from django.apps import AppConfig


class BackupsConfig(AppConfig):
    """App configuration."""

    name = "modoboa.backups"
    verbose_name = "Backup status"
    default_auto_field = "django.db.models.BigAutoField"
