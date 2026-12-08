"""Расчёт капитала игрока — общий для страницы портфеля и рейтинга.

Капитал = свободные деньги
        + деньги, зарезервированные лимитными покупками
        + стоимость всех позиций по текущей цене (вместе с активом,
          зарезервированным лимитными продажами — он по-прежнему принадлежит игроку).

Без учёта резервов выставленная лимитная заявка «съедала» бы капитал:
деньги ушли из кошелька в резерв, но никуда не потерялись.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

from trading.models import Order, Position

CENT = Decimal("0.01")


def round_money(value):
    """Округление для показа стоимости (не для расчётов сделок): до цента, 0.005 → 0.01."""
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass
class AccountSummary:
    """Сводка по счёту игрока. Все суммы в $."""

    cash: Decimal  # свободные деньги в кошельке
    reserved_cash: Decimal  # деньги в открытых лимитных покупках
    positions_value: Decimal  # стоимость позиций по текущим ценам
    rows: list = field(default_factory=list)  # строки таблицы позиций

    @property
    def equity(self):
        """Общий капитал."""
        return self.cash + self.reserved_cash + self.positions_value

    @property
    def pnl(self):
        """Прибыль или убыток относительно стартового капитала."""
        return self.equity - settings.START_BALANCE

    @property
    def pnl_percent(self):
        return (self.pnl / settings.START_BALANCE * 100).quantize(CENT)


def account_summary(user, positions=None, pending_orders=None):
    """Сводка по счёту пользователя.

    positions и pending_orders можно передать заранее загруженными
    (так рейтинг делает по 3 запроса на всех игроков, а не по 2 на каждого).
    """
    if positions is None:
        positions = Position.objects.filter(user=user, quantity__gt=0).select_related("asset")
    if pending_orders is None:
        pending_orders = Order.objects.filter(user=user, status=Order.Status.PENDING)

    rows = []
    for p in positions:
        price = p.asset.current_price or Decimal(0)
        rows.append({
            "position": p,
            "price": price,
            "value": round_money(p.quantity * price),
            "pnl": round_money((price - p.avg_price) * p.quantity),
        })
    reserved_cash = sum((o.reserved_cash for o in pending_orders if o.side == Order.Side.BUY), Decimal(0))
    return AccountSummary(
        cash=user.wallet.balance,
        reserved_cash=reserved_cash,
        positions_value=sum((r["value"] for r in rows), Decimal(0)),
        rows=rows,
    )
