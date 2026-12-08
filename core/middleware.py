from django.conf import settings
from django.utils import translation

from .i18n import DEFAULT_LANG, SUPPORTED_LANGS


class LanguageMiddleware:
    """Включает язык, выбранный пользователем кнопкой RU/EN.

    Выбор хранится в cookie (её ставит стандартная вьюха Django
    set_language, см. config/urls.py). Язык браузера специально не
    учитываем: по умолчанию сайт всегда открывается на русском.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        lang = request.COOKIES.get(settings.LANGUAGE_COOKIE_NAME, DEFAULT_LANG)
        if lang not in SUPPORTED_LANGS:
            lang = DEFAULT_LANG
        # activate() нужен и встроенным сообщениям Django (ошибки форм, валидаторы пароля)
        translation.activate(lang)
        request.LANGUAGE_CODE = lang
        response = self.get_response(request)
        response.headers.setdefault("Content-Language", lang)
        return response
