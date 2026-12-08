"""Торговые операции: рыночные и лимитные заявки, отмена, исполнение.

Все функции, которые меняют деньги или позиции, выполняются внутри
transaction.atomic, а изменяемые строки блокируются select_for_update.
Так два одновременных запроса не потратят одни и те же деньги дважды
(на PostgreSQL; SQLite блокирует базу целиком на время записи).

Как устроена позиция (trading/models.py, Position):
    quantity           — сколько актива у пользователя всего;
    reserved_quantity  — сколько из этого заблокировано в лимитных заявках на продажу;
    available          — quantity − reserved_quantity, этим можно распоряжаться.

Округление денег до центов всегда в пользу биржи: покупка — вверх
(ROUND_UP), продажа — вниз (ROUND_DOWN). Иначе на крошечных сделках
можно было бы покупать «бесплатно» или получать лишний цент.
"""

import logging
from decimal import ROUND_DOWN, ROUND_UP, Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import DatabaseError, transaction
from django.utils import timezone

from accounts.models import Wallet
from market.models import Asset

from .models import Order, Position, Trade

logger = logging.getLogger(__name__)

QTY_QUANT = Decimal("0.00000001")  # точность количества (как у Binance)
MONEY_QUANT = Decimal("0.01")  # точность денег — центы


def buy_cost(qty, price):
    """Сколько заплатить за покупку: округление до цента ВВЕРХ."""
    return (qty * price).quantize(MONEY_QUANT, rounding=ROUND_UP)


def sell_proceeds(qty, price):
    """Сколько получить за продажу: округление до цента ВНИЗ."""
    return (qty * price).quantize(MONEY_QUANT, rounding=ROUND_DOWN)


def check_min_total(total):
    """Сделки меньше минимальной суммы запрещены (по умолчанию $1, settings.MIN_ORDER_TOTAL)."""
    minimum = Decimal(settings.MIN_ORDER_TOTAL)
    if total < minimum:
        raise ValidationError(
            "Минимальная сумма сделки — %(min)s", code="too_small", params={"min": minimum},
        )


def get_position_locked(user, asset):
    """Позиция с блокировкой строки (select_for_update) внутри транзакции. Нет позиции — создаём пустую."""
    position, _ = Position.objects.select_for_update().get_or_create(user=user, asset=asset)
    return position


def validate_quantity(quantity):
    """Приводит количество к 8 знакам и проверяет, что оно больше нуля."""
    qty = quantity.quantize(QTY_QUANT)
    if qty <= 0:
        raise ValidationError("Количество должно быть больше нуля", code="bad_quantity")
    return qty


def check_available(position, qty):
    """Хватает ли свободного (не зарезервированного) актива для продажи."""
    if position.available < qty:
        raise ValidationError(
            "Недостаточно актива: есть %(have_qty)s, нужно %(need_qty)s",
            code="insufficient_asset", params={"have_qty": position.available, "need_qty": qty},
        )


def add_to_position(position, qty, price):
    """Покупка: увеличить позицию и пересчитать среднюю цену входа (средневзвешенную)."""
    new_qty = position.quantity + qty
    position.avg_price = (position.avg_price * position.quantity + price * qty) / new_qty
    position.quantity = new_qty
    position.save(update_fields=["quantity", "avg_price"])


def remove_from_position(position, qty, from_reserve=False):
    """Продажа: уменьшить позицию. Средняя цена при продаже не меняется;
    когда актив закончился, обнуляем и её."""
    position.quantity -= qty
    if from_reserve:
        position.reserved_quantity -= qty
    if position.quantity == 0:
        position.avg_price = Decimal(0)
    position.save(update_fields=["quantity", "reserved_quantity", "avg_price"])


@transaction.atomic
def execute_market_order(user, asset_id, side, quantity):
    """Рыночная заявка: покупка или продажа сразу по текущей цене актива."""
    asset = Asset.objects.select_for_update().get(pk=asset_id, is_active=True)
    if asset.current_price is None:
        raise ValidationError("Нет актуальной цены по этому активу", code="no_price")

    qty = validate_quantity(quantity)
    price = asset.current_price
    wallet = Wallet.objects.select_for_update().get(user=user)

    if side == Order.Side.BUY:
        total = buy_cost(qty, price)
        check_min_total(total)
        if wallet.balance < total:
            raise ValidationError(
                "Недостаточно средств: нужно %(need)s, на балансе %(have)s",
                code="insufficient_funds", params={"need": total, "have": wallet.balance},
            )
        wallet.balance -= total
        add_to_position(get_position_locked(user, asset), qty, price)
    else:
        try:
            position = Position.objects.select_for_update().get(user=user, asset=asset)
        except Position.DoesNotExist:
            raise ValidationError("Нет позиции по этому активу", code="no_position")
        check_available(position, qty)
        total = sell_proceeds(qty, price)
        check_min_total(total)
        remove_from_position(position, qty)
        wallet.balance += total
    wallet.save(update_fields=["balance"])

    order = Order.objects.create(
        user=user, asset=asset, side=side, order_type=Order.Type.MARKET,
        status=Order.Status.EXECUTED, quantity=qty, price=price,
        executed_at=timezone.now(),
    )
    Trade.objects.create(user=user, asset=asset, side=side, quantity=qty, price=price, total=total, order=order)
    logger.info("Рыночная сделка #%s: %s %s %s %s по %s $, сумма %s $",
                order.pk, user.username, side, qty, asset.symbol, price, total)
    return order


@transaction.atomic
def place_limit_order(user, asset_id, side, quantity, limit_price):
    """Лимитная заявка. При размещении РЕЗЕРВИРУЕМ средства (покупка)
    или актив (продажа), чтобы их нельзя было потратить второй раз до исполнения."""
    asset = Asset.objects.get(pk=asset_id, is_active=True)
    qty = validate_quantity(quantity)
    # цена с 8 знаками, а не 2: у дешёвых активов (ADA ~ 0.15 $) один цент — это уже 7 %
    price = limit_price.quantize(QTY_QUANT)
    if price <= 0:
        raise ValidationError("Цена заявки должна быть больше нуля", code="bad_price")

    if side == Order.Side.BUY:
        reserve = buy_cost(qty, price)
        check_min_total(reserve)
        wallet = Wallet.objects.select_for_update().get(user=user)
        if wallet.balance < reserve:
            raise ValidationError(
                "Недостаточно средств для резерва: нужно %(need)s",
                code="insufficient_funds", params={"need": reserve},
            )
        wallet.balance -= reserve
        wallet.save(update_fields=["balance"])
    else:
        check_min_total(sell_proceeds(qty, price))
        position = get_position_locked(user, asset)
        check_available(position, qty)
        position.reserved_quantity += qty  # актив остаётся в позиции, но становится недоступен
        position.save(update_fields=["reserved_quantity"])

    order = Order.objects.create(
        user=user, asset=asset, side=side, order_type=Order.Type.LIMIT,
        status=Order.Status.PENDING, quantity=qty, price=price,
    )
    logger.info("Лимитная заявка #%s размещена: %s %s %s %s по %s $",
                order.pk, user.username, side, qty, asset.symbol, price)
    return order


@transaction.atomic
def cancel_order(user, order_id):
    """Отмена ожидающей заявки с возвратом резерва: денег (покупка) или актива (продажа)."""
    order = Order.objects.select_for_update().select_related("asset").get(pk=order_id, user=user)
    if order.status != Order.Status.PENDING:
        raise ValidationError("Заявку уже нельзя отменить", code="not_pending")
    if order.side == Order.Side.BUY:
        wallet = Wallet.objects.select_for_update().get(user=user)
        wallet.balance += order.reserved_cash  # ровно столько, сколько зарезервировали
        wallet.save(update_fields=["balance"])
    else:
        position = get_position_locked(user, order.asset)
        position.reserved_quantity -= order.quantity  # актив снова свободен
        position.save(update_fields=["reserved_quantity"])
    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status"])
    logger.info("Заявка #%s отменена пользователем %s", order.pk, user.username)
    return order


@transaction.atomic
def execute_limit_order(order):
    """Исполнение лимитной заявки по её цене. Вызывается после обновления цен."""
    order = Order.objects.select_for_update().select_related("asset", "user").get(pk=order.pk)
    if order.status != Order.Status.PENDING:
        return None
    qty, price, user, asset = order.quantity, order.price, order.user, order.asset

    if order.side == Order.Side.BUY:
        total = order.reserved_cash  # деньги списаны при размещении — превращаем резерв в актив
        add_to_position(get_position_locked(user, asset), qty, price)
    else:
        total = sell_proceeds(qty, price)
        remove_from_position(get_position_locked(user, asset), qty, from_reserve=True)
        wallet = Wallet.objects.select_for_update().get(user=user)
        wallet.balance += total
        wallet.save(update_fields=["balance"])

    trade = Trade.objects.create(user=user, asset=asset, side=order.side, quantity=qty, price=price, total=total, order=order)
    order.status = Order.Status.EXECUTED
    order.executed_at = timezone.now()
    order.save(update_fields=["status", "executed_at"])
    logger.info("Лимитная заявка #%s исполнена: %s %s %s по %s $", order.pk, order.side, qty, asset.symbol, price)
    return trade


def order_is_triggered(order, price):
    """Дошла ли цена до лимита: покупка — цена упала до лимита, продажа — выросла."""
    if order.side == Order.Side.BUY:
        return price <= order.price
    return price >= order.price


def process_pending_limit_orders():
    """Проверяет все ожидающие заявки против текущих цен и исполняет сработавшие.
    Возвращает число исполненных заявок."""
    executed = 0
    orders = Order.objects.select_related("asset", "user").filter(
        status=Order.Status.PENDING, asset__current_price__isnull=False
    )
    for order in orders:
        if not order_is_triggered(order, order.asset.current_price):
            continue
        try:
            execute_limit_order(order)
            executed += 1
        except (ValidationError, DatabaseError):
            # Не смогли исполнить (например, ошибка базы) — отменяем заявку,
            # cancel_order вернёт зарезервированные деньги или актив.
            logger.exception("Не удалось исполнить лимитную заявку #%s, отменяем", order.pk)
            try:
                cancel_order(order.user, order.pk)
            except (ValidationError, DatabaseError):
                logger.exception("Не удалось отменить заявку #%s", order.pk)
    return executed
