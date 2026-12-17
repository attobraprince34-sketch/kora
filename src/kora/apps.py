from django.apps import AppConfig

from kora import bootstrap


class KoraConfig(AppConfig):
    """Django application configuration for Kora."""

    name = "kora"
    verbose_name = "Kora"

    def ready(self) -> None:
        """Start Kora once every application is loaded."""
        bootstrap.run()
