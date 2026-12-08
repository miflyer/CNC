"""Шаблонные теги интерфейса. Подключены как builtins (settings.TEMPLATES),
поэтому {% load ui %} писать не нужно.

    {% t "Рынок" %}              -> «Рынок» или «Market»
    {% money wallet.balance %}   -> «$10,000.00» или «30 061,00 Br»
    {% price asset.current_price %}
    {% pct asset.change_24h %}   -> «+1,50 %»
    {% qty position.quantity %}  -> «0,5»
"""

from django import template
from django.utils import dateformat, timezone, translation

from core import currency as cur
from core import i18n

register = template.Library()


def _lang(context):
    """Язык из контекста шаблона (или текущий язык запроса)."""
    return context.get("lang") or i18n.get_lang()


def _currency(context):
    """Валюта отображения из контекста шаблона."""
    return context.get("currency") or cur.get_currency(_lang(context))


@register.simple_tag(takes_context=True)
def t(context, text):
    """{% t "Рынок" %} — перевод строки на язык интерфейса."""
    return i18n.t(str(text), _lang(context))


@register.simple_tag(takes_context=True)
def money(context, value, decimals=2):
    """{% money value %} — сумма в $ в валюте интерфейса: «$1,234.56» или «3 703,70 Br»."""
    return cur.format_money(value, _currency(context), _lang(context), decimals)


@register.simple_tag(takes_context=True)
def price(context, value):
    """{% price value %} — цена актива; знаков после запятой больше у дешёвых активов."""
    return cur.format_price(value, _currency(context), _lang(context))


@register.simple_tag(takes_context=True)
def pct(context, value, signed=True):
    """{% pct value %} — процент со знаком: «+2,50 %». С False знак «+» не ставится."""
    return cur.format_percent(value, _lang(context), signed)


@register.simple_tag(takes_context=True)
def qty(context, value):
    """{% qty value %} — количество без хвостовых нулей: «0,5»."""
    return cur.format_quantity(value, _lang(context))



# Формат даты и времени для каждого языка: 29.11.2026 16:43 и Nov 29, 2026 16:43
DATE_FORMATS = {
    "ru": {"datetime": "d.m.Y H:i", "date": "d.m.Y"},
    "en": {"datetime": "M j, Y H:i", "date": "M j, Y"},
}


@register.simple_tag(takes_context=True)
def dt(context, value, kind="datetime"):
    """{% dt trade.created_at %} — дата и время в формате языка интерфейса, в часовом поясе сайта.
    {% dt value "date" %} — только дата."""
    if not value:
        return "—"
    lang = _lang(context)
    fmt = DATE_FORMATS.get(lang, DATE_FORMATS["ru"])[kind]
    with translation.override(lang):  # названия месяцев (Nov / ноя) — на языке интерфейса
        return dateformat.format(timezone.localtime(value), fmt)
