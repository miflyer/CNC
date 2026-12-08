import logging
from collections import defaultdict
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from accounts.models import Wallet
from trading.models import Order, Position, Trade

from .serializers import get_serializer
from .services import account_summary

logger = logging.getLogger(__name__)

def shares(summary):
    """Доли позиций, денег и резерва в капитале, % — для полоски «структура портфеля»."""
    equity = summary.equity

    def share(value):
        return (value / equity * 100).quantize(Decimal("0.1")) if equity else Decimal(0)

    for row in summary.rows:
        row["share"] = share(row["value"])
    return share(summary.cash), share(summary.reserved_cash)


@login_required
def portfolio(request):
    """Портфель: свободные деньги, резерв заявок, позиции по текущим ценам, прибыль от старта."""
    pending_orders = list(
        Order.objects.filter(user=request.user, status=Order.Status.PENDING).select_related("asset")
    )
    summary = account_summary(request.user, pending_orders=pending_orders)
    cash_share, reserved_share = shares(summary)
    return render(request, "portfolio/portfolio.html", {
        "summary": summary,
        "rows": summary.rows,
        "cash_share": cash_share,
        "reserved_share": reserved_share,
        "start_balance": settings.START_BALANCE,
        "pending_orders": pending_orders,
    })


@login_required
def history(request):
    """История исполненных сделок пользователя, по 20 на страницу."""
    trades = Trade.objects.filter(user=request.user).select_related("asset")
    page_obj = Paginator(trades, 20).get_page(request.GET.get("page"))
    return render(request, "portfolio/history.html", {"page_obj": page_obj})


@login_required
def history_export(request, fmt):
    """Скачать всю историю сделок файлом: /history/export/json/ (или xml, bin)."""
    serializer = get_serializer(fmt)
    if serializer is None:
        raise Http404("Неизвестный формат")
    trades = Trade.objects.filter(user=request.user).select_related("asset")
    response = HttpResponse(serializer.serialize(trades), content_type=serializer.content_type)
    filename = f"trades_{request.user.username}_{timezone.localdate():%Y-%m-%d}.{serializer.extension}"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    logger.info("Экспорт истории: %s, формат %s, сделок %d", request.user.username, fmt, len(trades))
    return response


def leaderboard(request):
    """Публичный рейтинг игроков по капиталу (с учётом резервов в заявках).

    Позиции и заявки всех игроков загружаются тремя запросами, а не по запросу на каждого.
    """
    positions, orders = defaultdict(list), defaultdict(list)
    for p in Position.objects.filter(quantity__gt=0).select_related("asset"):
        positions[p.user_id].append(p)
    for o in Order.objects.filter(status=Order.Status.PENDING):
        orders[o.user_id].append(o)

    rows = []
    for wallet in Wallet.objects.select_related("user"):
        user = wallet.user
        summary = account_summary(user, positions[user.id], orders[user.id])
        rows.append({
            "username": user.username,
            "is_me": user.id == request.user.id,
            "equity": summary.equity,
            "pnl": summary.pnl,
            "pnl_percent": summary.pnl_percent,
        })
    rows.sort(key=lambda row: row["equity"], reverse=True)
    return render(request, "portfolio/leaderboard.html", {"rows": rows})
