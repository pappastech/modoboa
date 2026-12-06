"""AppConfig for Bayes training reports."""

from django.apps import AppConfig


class BayesConfig(AppConfig):
    """App configuration."""

    name = "modoboa.bayes"
    verbose_name = "Bayes training"
    default_auto_field = "django.db.models.BigAutoField"
