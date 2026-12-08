import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.views.decorators.http import require_POST

from core.currency import format_money, format_quantity, get_currency, to_usd
from core.i18n import get_lang, t

from .forms import TradeForm
from .models import Order
from .services import cancel_order, execute_market_order, place_limit_order

logger = logging.getLogger(__name__)

# Названия полей формы сделки для текста ошибки («Количество — Обязательное поле.»)
FIELD_LABELS = {"quantity": "Количество", "limit_price": "Цена лимита", "asset": "Актив"}

# Параметры ошибок из services.py, которые являются суммами в $ (остальные — количество)
MONEY_PARAMS = {"need", "have", "min"}


def error_text(exc):
    """Текст ValidationError из services.py на языке пользователя.

    Сервисы ничего не знают о языке и валюте: они кладут шаблон сообщения
    и сырые числа в params. Здесь переводим шаблон и форматируем суммы
    (в BYN для русского интерфейса).
    """
    lang = get_lang()
    currency = get_currency(lang)
    error = exc.error_list[0]
    params = {
        key: format_money(value, currency, lang) if key in MONEY_PARAMS else format_quantity(value, lang)
        for key, value in (error.params or {}).items()
    }
    message = t(error.message)
    return message % params if params else message


@login_required
@require_POST
def place_order(request):
    """Приём заявки из формы: рыночная исполняется сразу, лимитная резервирует средства."""
    form = TradeForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        try:
            if data["order_type"] == Order.Type.MARKET:
                execute_market_order(request.user, data["asset"].pk, data["side"], data["quantity"])
                messages.success(request, t("Сделка исполнена по рыночной цене"))
            else:
                # Цену лимита пользователь вводит в валюте интерфейса (BYN или $),
                # а система живёт в долларах — переводим.
                rate = get_currency(get_lang())["rate"]
                place_limit_order(
                    request.user, data["asset"].pk, data["side"],
                    data["quantity"], to_usd(data["limit_price"], rate),
                )
                messages.success(request, t("Лимитная заявка размещена"))
        except ValidationError as exc:
            logger.warning("Сделка отклонена (%s): %s", request.user.username, exc.messages[0])
            messages.error(request, error_text(exc))
    else:
        # показываем первую конкретную ошибку формы, а не общее «что-то не так»
        field, errors = next(iter(form.errors.items()))
        label = FIELD_LABELS.get(field)
        detail = f"{t(label)} — {errors[0]}" if label else errors[0]
        messages.error(request, f'{t("Проверьте данные заявки")}: {detail}')

    # возвращаемся на страницу актива; актив берём из проверенных данных формы,
    # а если он не прошёл проверку — на главную
    asset = form.cleaned_data.get("asset") if hasattr(form, "cleaned_data") else None
    if asset is None:
        return redirect("index")
    return redirect("asset_detail", symbol=asset.symbol)


@login_required
@require_POST
def cancel_order_view(request, order_id):
    """Отмена своей заявки. Чужую найти нельзя — будет 404."""
    order = get_object_or_404(Order, pk=order_id, user=request.user)
    try:
        cancel_order(request.user, order.pk)
        messages.success(request, t("Заявка отменена, средства возвращены"))
    except ValidationError as exc:
        messages.error(request, error_text(exc))
    # вернуть туда, откуда отменяли (страница актива или портфель)
    if request.POST.get("next") == "portfolio":
        return redirect("portfolio")
    return redirect("asset_detail", symbol=order.asset.symbol)
