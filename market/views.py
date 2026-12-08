import secrets

from django.conf import settings
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.template.loader import render_to_string

from trading.models import Order, Position

from .analysis import SMA_PERIOD, make_signal, sparkline_points
from .models import Asset, CurrencyRate
from .services import update_market_data

ALLOWED_INTERVALS = ("1h", "1d")


def intervals_for(asset):
    """У крипты есть часовые свечи, у валют (данные ЕЦБ) — только дневные."""
    return ["1h", "1d"] if asset.asset_type == Asset.AssetType.CRYPTO else ["1d"]


def recent_closes(asset, limit):
    """Последние `limit` цен закрытия по основному интервалу актива, от старых к новым."""
    interval = intervals_for(asset)[0]
    closes = asset.candles.filter(interval=interval).order_by("-timestamp").values_list("close", flat=True)[:limit]
    return list(closes)[::-1]


def asset_signal_data(asset):
    """Сигнал «покупать / продавать / держать» для актива по свежим данным."""
    return make_signal(asset.current_price, recent_closes(asset, SMA_PERIOD), asset.asset_type)


def index(request):
    """Главная: таблица активов с ценой, изменением, мини-графиком и подсказкой."""
    assets = Asset.objects.filter(is_active=True, current_price__isnull=False).order_by("asset_type", "symbol")
    rows = []
    for asset in assets:
        closes = recent_closes(asset, 48)  # мини-график: ~2 суток часовых свечей или 48 дней
        rows.append({
            "asset": asset,
            "sparkline": sparkline_points(closes),
            "spark_up": len(closes) < 2 or closes[-1] >= closes[0],
            # для подсказки хватает последних 20 закрытий из тех же данных — второй запрос не нужен
            "signal": make_signal(asset.current_price, closes[-SMA_PERIOD:], asset.asset_type),
        })
    rising = sum(1 for a in assets if (a.change_24h or 0) >= 0)
    last_update = max((a.updated_at for a in assets if a.updated_at), default=None)
    return render(request, "market/index.html", {
        "rows": rows,
        "stats": {
            "total": len(rows),
            "rising": rising,
            "falling": len(rows) - rising,
            "last_update": last_update,
        },
        "byn_rate": CurrencyRate.objects.filter(code="BYN").first(),
    })


def asset_detail(request, symbol):
    """Страница актива: график, подсказка, форма сделки, позиция и открытые заявки пользователя."""
    asset = get_object_or_404(Asset, symbol=symbol.upper(), is_active=True)
    intervals = intervals_for(asset)
    context = {
        "asset": asset,
        "intervals": intervals,
        "default_interval": intervals[0],
        "signal": asset_signal_data(asset),
        "sma_period": SMA_PERIOD,
        "signal_interval": intervals[0],
    }
    if request.user.is_authenticated:
        context["position"] = Position.objects.filter(user=request.user, asset=asset, quantity__gt=0).first()
        context["pending_orders"] = Order.objects.filter(
            user=request.user, asset=asset, status=Order.Status.PENDING
        )
    return render(request, "market/detail.html", context)


def asset_candles(request, symbol):
    """JSON со свечами для графика: последние 300 штук выбранного интервала."""
    asset = get_object_or_404(Asset, symbol=symbol.upper(), is_active=True)
    interval = request.GET.get("interval", "1d")
    allowed = intervals_for(asset)
    if interval not in allowed:
        interval = allowed[0]
    # последние 300 свечей (берём с конца, потом разворачиваем по времени)
    candles = list(asset.candles.filter(interval=interval).order_by("-timestamp")[:300])[::-1]
    data = [
        {
            "time": int(c.timestamp.timestamp()),
            "open": float(c.open),
            "high": float(c.high),
            "low": float(c.low),
            "close": float(c.close),
        }
        for c in candles
    ]
    return JsonResponse({"candles": data})


def asset_signal(request, symbol):
    """Свежая подсказка для страницы актива — её опрашивает JS раз в 15 секунд.

    Отдаём готовый HTML-фрагмент (тот же шаблон, что и при первой отрисовке),
    чтобы не дублировать разметку и переводы в JavaScript.
    """
    asset = get_object_or_404(Asset, symbol=symbol.upper(), is_active=True)
    signal = asset_signal_data(asset)
    html = render_to_string(
        "market/_signal.html",
        {"asset": asset, "signal": signal, "sma_period": SMA_PERIOD, "signal_interval": intervals_for(asset)[0]},
        request=request,
    )
    return JsonResponse({"action": signal["action"], "forecast": signal["forecast"], "html": html})


def prices_json(request):
    """Текущие цены всех активов (в $) — для polling-обновления на страницах."""
    assets = Asset.objects.filter(is_active=True, current_price__isnull=False)
    return JsonResponse(
        {a.symbol: {"price": f"{a.current_price.normalize():f}", "change": str(a.change_24h or 0)} for a in assets}
    )


def price_update_trigger(request, token):
    """Обновление цен и исполнение лимитных заявок по секретному URL.

    Нужно для бесплатного хостинга: внешний cron (например, cron-job.org)
    периодически дёргает https://<сайт>/update-prices/<токен>/ —
    так цены свежие, а «уснувший» бесплатный сервис просыпается.
    """
    # compare_digest сравнивает за одинаковое время, поэтому токен нельзя подобрать
    # по тому, насколько быстро сервер ответил «неверно»
    # (сравниваем байты: compare_digest не принимает строки с не-ASCII символами)
    if not secrets.compare_digest(token.encode(), settings.PRICE_UPDATE_TOKEN.encode()):
        return HttpResponseForbidden("Неверный токен")

    from trading.services import process_pending_limit_orders

    errors = update_market_data()
    executed = process_pending_limit_orders()
    return JsonResponse({"errors": errors, "limit_orders_executed": executed})
