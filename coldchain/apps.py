from django.apps import AppConfig


class ColdchainConfig(AppConfig):
    """Immutal's FYP modules: companies, records, daily seals and the dashboard.

    The old credential prototype stays in its own app, credential_api.
    """

    default_auto_field = "django.db.models.BigAutoField"
    name = "coldchain"
    verbose_name = "Immutal cold chain"
