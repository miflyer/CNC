from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    # стандартная вьюха Django set_language: кнопка RU/EN ставит cookie с языком
    path("i18n/", include("django.conf.urls.i18n")),
    path("", include("accounts.urls")),
    path("", include("market.urls")),
    path("", include("trading.urls")),
    path("", include("portfolio.urls")),
]
