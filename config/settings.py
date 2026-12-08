from pathlib import Path #Модуль для работы с путями
import os  # для чтения переменных окружения (настройки деплоя)
import sys
from decimal import Decimal

from django.core.exceptions import ImproperlyConfigured

# Это корневая директория проекта
# __file__ путь к текущему файлу (settings.py).
# .resolve() превращает путь в абсолютный (убирает относительность и симлинки).
# .parent берёт родительскую папку.
BASE_DIR = Path(__file__).resolve().parent.parent

# DEBUG (режим разработки: подробные страницы ошибок, без проверки домена).
# Локально переменная не задана -> включён; на сервере задаём DEBUG=0.
DEBUG = os.environ.get("DEBUG", "1").lower() in ("1", "true", "yes")

# Секреты берём только из окружения (файл .env в git не попадает, образец — .env.example).
# В режиме разработки, если переменных нет, подставляются заведомо небезопасные
# значения-заглушки. На сервере (DEBUG выключен) без настоящих значений сайт не запустится —
# так нельзя случайно выложить сайт с ключом из исходного кода.
SECRET_KEY = os.environ.get("SECRET_KEY") or ("django-insecure-dev-only" if DEBUG else "")
PRICE_UPDATE_TOKEN = os.environ.get("PRICE_UPDATE_TOKEN") or ("dev-token" if DEBUG else "")
if not DEBUG and (not SECRET_KEY or not PRICE_UPDATE_TOKEN):
    raise ImproperlyConfigured("На сервере задайте переменные окружения SECRET_KEY и PRICE_UPDATE_TOKEN")

# Домены, которые разрешено обслуживать: "cnc.onrender.com" или несколько через запятую
_raw_hosts = os.environ.get("ALLOWED_HOSTS", "")
ALLOWED_HOSTS = [h.strip() for h in _raw_hosts.split(",") if h.strip()]

# Стартовый капитал игрока в $ и минимальная сумма одной сделки в $
START_BALANCE = Decimal("10000")
MIN_ORDER_TOTAL = Decimal("1.00")

# Адреса, с которых разрешены POST-формы при работе через HTTPS (защита от CSRF):
# "https://cnc.onrender.com" или несколько через запятую.
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

if not DEBUG:
    # хостинг (Render) принимает HTTPS и передаёт запрос приложению по HTTP с заголовком
    # X-Forwarded-Proto — по нему Django понимает, что соединение защищённое
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True  # cookie входа — только по HTTPS
    CSRF_COOKIE_SECURE = True

# список подключённых Django-приложений
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    # статику в разработке отдаёт whitenoise (без кеша), а не runserver —
    # иначе браузер держит старые версии JS-модулей
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",

    # Наши приложения
    "core",  # язык, валюта, тема, общие шаблонные теги
    "accounts",
    "market",
    "trading",
    "portfolio",
]

# слои обработки запроса/ответа
# порядок важен
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # раздача статики без nginx
    "django.contrib.sessions.middleware.SessionMiddleware",
    "core.middleware.LanguageMiddleware",  # RU/EN из cookie (после сессий, до остального)
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# главный модуль маршрутизации, указывает, где лежит корневой urls.py, который Django читает первым
ROOT_URLCONF = "config.urls"

# стандартный шаблонизатор
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"], # Порядок поиска шаблона: сначала папки из DIRS, потом templates/ каждого приложения.
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.ui",  # lang и currency в каждом шаблоне
            ],
            # теги {% t %}, {% money %}, {% price %} доступны без {% load %}
            "builtins": ["core.templatetags.ui"],
        },
    },
]

# точки входа синхронных и асинхронных серверов (Web Server Gateway Interface)
WSGI_APPLICATION = "config.wsgi.application" #(Web Server Gateway Interface)
ASGI_APPLICATION = "config.asgi.application"

DATABASE_URL = os.environ.get("DATABASE_URL")
if DATABASE_URL:
    # На сервере: внешняя база (например, Neon — бесплатный PostgreSQL).
    # Данные переживают перезапуски/пересборки контейнера.
    # conn_max_age держит соединение открытым, чтобы gunicorn не открывал
    # новое на каждый запрос.
    import dj_database_url

    DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=600)}
else:
    # Локально — SQLite (файл рядом, ничего ставить не надо).
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    # Наш валидатор: строчная + заглавная буква, цифра и спецсимвол
    {"NAME": "core.validators.PasswordStrengthValidator"},
]

LANGUAGE_CODE = "ru"  # язык по умолчанию
# Языки интерфейса. Переключаются кнопкой RU/EN (core/middleware.py)
LANGUAGES = [
    ("ru", "Русский"),
    ("en", "English"),
]
# Курс USD -> BYN на случай, если API Нацбанка недоступно и в базе ещё пусто
DEFAULT_USD_BYN_RATE = "3.00"
TIME_ZONE = "Europe/Minsk"
USE_I18N = True # При True Django умеет переключать язык в зависимости от настроек пользователя.
USE_TZ = True # При True поле datetime будет aware (с таймзоной),

STATIC_URL = "static/"
# Версия статики для ссылок вида style.css?v=...: время последнего изменения
# файлов в static/. Поменяли CSS или JS — поменялась версия, браузер скачает новый файл.
# Считается по файлам, а не по времени запуска, поэтому одинакова у всех процессов сервера.
ASSET_VERSION = str(int(max((f.stat().st_mtime for f in (BASE_DIR / "static").rglob("*") if f.is_file()), default=0)))
STATICFILES_DIRS = [
    BASE_DIR / "static",
]
STATIC_ROOT = BASE_DIR / "staticfiles"  # сюда собирает collectstatic (для продакшена)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------- Журналирование ----------
# Логи пишутся в консоль и в файл logs/cnc.log. Файл «ротируется»: при 1 МБ
# переименовывается в cnc.log.1 и начинается новый (хранится 5 старых).
# Уровни: DEBUG — подробности, INFO — обычные события (сделка, вход),
# WARNING — что-то пошло не так, но работаем дальше, ERROR — сбой.
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")
if "test" in sys.argv:
    LOG_LEVEL = "CRITICAL"  # при прогоне тестов журнал не засоряет вывод (assertLogs работает и так)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "{asctime} [{levelname}] {name}: {message}",
            "style": "{",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "verbose"},
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": LOG_DIR / "cnc.log",
            "maxBytes": 1024 * 1024,
            "backupCount": 5,
            "encoding": "utf-8",
            "formatter": "verbose",
        },
    },
    # логгер на каждое наше приложение: getLogger(__name__) в модуле market.services
    # попадает в логгер "market"
    "loggers": {
        app: {"handlers": ["console", "file"], "level": LOG_LEVEL, "propagate": False}
        for app in ("core", "accounts", "market", "trading", "portfolio")
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
}

LOGIN_REDIRECT_URL = "index"
LOGOUT_REDIRECT_URL = "index"
LOGIN_URL = "login"  # куда перенаправляет login_required
