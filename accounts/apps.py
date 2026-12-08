from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "accounts"

    def ready(self):
        """Подключает обработчики сигналов при старте приложения."""
        # подключаем обработчики сигналов
        import accounts.signals  # noqa: F401
