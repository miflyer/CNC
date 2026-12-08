"""Валюта отображения и форматирование чисел.

Внутри системы ВСЕ деньги хранятся в долларах (кошелёк, сделки, цены).
Для русского интерфейса суммы пересчитываются в белорусские рубли
по официальному курсу Нацбанка РБ, для английского остаются в $.
Пересчёт только при показе — в базе ничего не меняется.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings

CURRENCIES = {
    "ru": {"code": "BYN", "symbol": "Br"},
    "en": {"code": "USD", "symbol": "$"},
}

NBSP = " "  # неразрывный пробел: «1 234,56 Br» не разъедется на две строки


def get_usd_byn_rate():
    """Последний сохранённый курс 1 USD в BYN (или запасной из настроек)."""
    from market.models import CurrencyRate  # импорт здесь, чтобы не было цикла при загрузке

    rate = CurrencyRate.objects.filter(code="BYN").values_list("rate", flat=True).first()
    return rate if rate else Decimal(settings.DEFAULT_USD_BYN_RATE)


def get_currency(lang):
    """Валюта для языка: код, символ и курс к доллару."""
    info = dict(CURRENCIES.get(lang, CURRENCIES["en"]))
    info["rate"] = get_usd_byn_rate() if info["code"] == "BYN" else Decimal(1)
    return info


def to_display(usd, rate):
    """Доллары -> валюта отображения."""
    return Decimal(usd) * Decimal(rate)


def to_usd(amount, rate):
    """Валюта отображения -> доллары (например, цена лимитной заявки из формы)."""
    return Decimal(amount) / Decimal(rate)


def price_decimals(value):
    """Сколько знаков после запятой показывать у цены.

    BTC за 90 000 — копейки не важны; ADA за 0.35 или EUR за 1.08 — важны.
    """
    value = abs(Decimal(value))
    if value >= 100:
        return 2
    if value >= 1:
        return 4
    return 6


def format_number(value, decimals, lang):
    """1234567.891 -> «1 234 567,89» (ru) или «1,234,567.89» (en)."""
    value = Decimal(value).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)
    text = f"{abs(value):,.{decimals}f}"  # 1,234,567.89
    if lang == "ru":
        text = text.replace(",", NBSP).replace(".", ",")
    return ("-" if value < 0 else "") + text


def format_money(usd, currency, lang, decimals=2):
    """Сумма в долларах -> строка в валюте отображения: «$1,234.56» или «3 703,70 Br»."""
    if usd is None:
        return "—"
    number = format_number(to_display(usd, currency["rate"]), decimals, lang)
    negative = number.startswith("-")
    number = number.lstrip("-")
    if currency["code"] == "USD":
        text = f"${number}"
    else:
        text = f"{number}{NBSP}{currency['symbol']}"
    return ("-" if negative else "") + text


def format_price(usd, currency, lang):
    """Цена актива: как деньги, но с подходящим числом знаков."""
    if usd is None:
        return "—"
    return format_money(usd, currency, lang, price_decimals(to_display(usd, currency["rate"])))


def format_quantity(value, lang):
    """Количество актива без хвостовых нулей: 10.00000000 -> «10», 0.5 -> «0,5»."""
    if value is None:
        return "—"
    value = Decimal(value).normalize()
    decimals = max(-value.as_tuple().exponent, 0)
    return format_number(value, decimals, lang)


def format_percent(value, lang, signed=True):
    """2.5 -> «+2,50 %» (ru) или «+2.50%» (en)."""
    if value is None:
        return "—"
    value = Decimal(value)
    text = format_number(value, 2, lang)
    if signed and value > 0:
        text = "+" + text
    return f"{text}{NBSP}%" if lang == "ru" else f"{text}%"
