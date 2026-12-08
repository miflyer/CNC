"""Загрузка рыночных данных в нашу базу (паттерн «Фасад»).

Принцип: клиенты сайта НИКОГДА не ходят во внешние API напрямую.
Команда update_prices (или cron по секретному URL) вызывает update_market_data(),
та забирает котировки и свечи через источники из market/sources.py
и складывает их в базу. Сайт раздаёт пользователям уже свои данные.

Этот модуль не знает, как устроены API Binance или Kraken: он работает
с абстрактным PriceSource и получает готовые Quote/CandleData.
"""

import logging

from django.utils import timezone

from .models import Asset, Candle, CurrencyRate
from .sources import NbrbRateSource, SourceUnavailable, source_for

logger = logging.getLogger(__name__)

CRYPTO_INTERVALS = ("1h", "1d")
FOREX_HISTORY_DAYS = 180


# ---------- Сохранение в базу ----------

def save_quotes(assets, quotes):
    """Записывает котировки {символ: Quote} в поля актива одним запросом."""
    now = timezone.now()
    updated = []
    for asset in assets:
        quote = quotes.get(asset.symbol)
        if not quote:
            continue
        asset.current_price = quote.price
        asset.change_24h = quote.change_24h
        asset.updated_at = now
        updated.append(asset)
    Asset.objects.bulk_update(updated, ["current_price", "change_24h", "updated_at"])
    return len(updated)


def save_candles(asset, interval, candles):
    """Сохраняет свечи: новые добавляет, уже существующие обновляет.

    Последняя свеча в ответе биржи ещё не закрыта (час или день не закончился),
    её максимум, минимум и цена закрытия меняются. Поэтому при совпадении
    (актив, интервал, время) свеча не пропускается, а перезаписывается —
    иначе она «замёрзла» бы с ценами на момент первой загрузки.
    """
    Candle.objects.bulk_create(
        [
            Candle(
                asset=asset, interval=interval, timestamp=c.timestamp,
                open=c.open, high=c.high, low=c.low, close=c.close, volume=c.volume,
            )
            for c in candles
        ],
        update_conflicts=True,
        unique_fields=["asset", "interval", "timestamp"],
        update_fields=["open", "high", "low", "close", "volume"],
    )


# ---------- Крипта ----------

def fetch_crypto_quotes(assets):
    """Котировки крипты: Binance, при недоступности — Kraken."""
    return save_quotes(assets, source_for(Asset.AssetType.CRYPTO).fetch_quotes(assets))


def fetch_crypto_candles(asset, interval, limit=200):
    """Свечи крипты: Binance, при недоступности — Kraken."""
    save_candles(asset, interval, source_for(Asset.AssetType.CRYPTO).fetch_candles(asset, interval, limit))


# ---------- Валюты ----------

def fetch_forex_data(asset, days=FOREX_HISTORY_DAYS):
    """Котировка и дневные свечи валютной пары за полгода (данные ЕЦБ)."""
    source = source_for(Asset.AssetType.FOREX)
    save_candles(asset, "1d", source.fetch_candles(asset, "1d", days))
    save_quotes([asset], source.fetch_quotes([asset]))


# ---------- Курс USD -> BYN ----------

def fetch_byn_rate():
    """Официальный курс Нацбанка РБ: сохраняет и возвращает, сколько BYN за 1 USD."""
    rate = NbrbRateSource().fetch_usd_rate()
    CurrencyRate.objects.update_or_create(code="BYN", defaults={"rate": rate})
    logger.info("Курс НБРБ обновлён: 1 USD = %s BYN", rate)
    return rate


# ---------- Оркестратор ----------

def update_market_data():
    """Обновляет котировки, свечи и курс BYN. Возвращает список текстов ошибок.

    Ошибка одного источника не останавливает остальное: если Frankfurter
    недоступен, крипта всё равно обновится.
    """
    errors = []
    assets = list(Asset.objects.filter(is_active=True))
    crypto = [a for a in assets if a.asset_type == Asset.AssetType.CRYPTO]
    forex = [a for a in assets if a.asset_type == Asset.AssetType.FOREX]

    if crypto:
        try:
            fetch_crypto_quotes(crypto)
        except SourceUnavailable as exc:
            errors.append(f"котировки крипты: {exc}")
        for asset in crypto:
            for interval in CRYPTO_INTERVALS:
                try:
                    fetch_crypto_candles(asset, interval)
                except SourceUnavailable as exc:
                    errors.append(f"свечи {asset.symbol} {interval}: {exc}")

    for asset in forex:
        try:
            fetch_forex_data(asset)
        except SourceUnavailable as exc:
            errors.append(f"данные {asset.symbol}: {exc}")

    try:
        fetch_byn_rate()
    except SourceUnavailable as exc:
        errors.append(f"курс BYN: {exc}")

    for error in errors:
        logger.error("Обновление рынка: %s", error)
    logger.info("Обновление рынка завершено: активов %d, ошибок %d", len(assets), len(errors))
    return errors
