from django.conf import settings

from .currency import get_currency
from .i18n import get_lang


def ui(request):
    """Переменные, которые нужны каждому шаблону: язык и валюта отображения."""
    lang = get_lang()
    return {
        "lang": lang,
        "currency": get_currency(lang),
        "asset_version": settings.ASSET_VERSION,
        "start_balance": settings.START_BALANCE,
    }
