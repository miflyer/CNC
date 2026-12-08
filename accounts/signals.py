"""Обработчики сигналов (паттерн «Наблюдатель»).

Django рассылает сигнал, когда что-то происходит (пользователь сохранён,
вошёл, вышел), а эти функции на него подписаны. Код регистрации и входа
о них ничего не знает — связь только через сигнал.
"""

import logging

from django.conf import settings
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Wallet

logger = logging.getLogger(__name__)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_wallet_for_new_user(sender, instance, created, **kwargs):
    """У любого нового пользователя сразу есть кошелёк со стартовым капиталом."""
    if created:
        Wallet.objects.get_or_create(user=instance)
        logger.info("Новый пользователь %s, кошелёк создан", instance.username)


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    """Запись в журнал об успешном входе."""
    logger.info("Вход: %s", user.username)


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    """Запись в журнал о выходе."""
    logger.info("Выход: %s", getattr(user, "username", "?"))


@receiver(user_login_failed)
def log_login_failed(sender, credentials, request=None, **kwargs):
    """Неудачная попытка входа. Пароль в журнал НЕ пишем — только логин."""
    logger.warning("Неудачный вход: логин %r", credentials.get("username"))
