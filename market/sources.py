"""Источники рыночных данных: иерархия классов и паттерны проектирования.

Каждая биржа или банк отдаёт данные в своём формате. Чтобы остальной код
не зависел от этих форматов, все источники приведены к одному интерфейсу:

    HttpSource             — общий код HTTP-запросов к внешним API
    ├── PriceSource (абстрактный класс)
    │   ├── BinanceSource      — крипта, основной источник
    │   ├── KrakenSource       — крипта, запасной (работает и в США)
    │   ├── FrankfurterSource  — валютные пары, данные ЕЦБ
    │   └── FallbackSource     — источник-цепочка: пробует несколько по очереди
    └── NbrbRateSource     — официальный курс USD -> BYN (Нацбанк РБ)

Принципы ООП:
  * абстракция — PriceSource описывает, ЧТО умеет источник (котировки, свечи),
    не говоря КАК; вызывающий код знает только этот интерфейс;
  * инкапсуляция — адреса API, коды пар, разбор JSON спрятаны внутри классов
    (атрибуты и методы с подчёркиванием — в Python это соглашение «не трогать снаружи»),
    наружу выходят готовые Quote и CandleData;
  * наследование — общая логика (HTTP-запрос, обработка ошибок, фильтр активов)
    написана один раз в HttpSource и PriceSource, наследники её получают;
  * полиморфизм — services.py вызывает source.fetch_quotes() и не знает,
    Binance это, Kraken или целая цепочка источников.

Паттерны:
  * Стратегия — источник можно подменить, не меняя код, который его использует;
  * Адаптер — каждый класс переводит чужой формат API в наши Quote/CandleData;
  * Шаблонный метод — fetch_quotes/fetch_candles в базовом классе задают
    порядок шагов, а наследники реализуют только шаги _load_quotes/_load_candles;
  * Цепочка обязанностей — FallbackSource передаёт запрос следующему источнику,
    если предыдущий не ответил; при этом сам является источником (как в «Компоновщике»),
    поэтому вызывающий код не отличает цепочку от одиночного источника;
  * Простая фабрика — функция source_for() решает, какой объект создать, по типу актива.

Источники НЕ трогают базу данных — только получают и разбирают данные.
Сохранение — забота market/services.py.
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import requests

logger = logging.getLogger(__name__)


# ---------- Данные, которые возвращают все источники ----------

@dataclass(frozen=True)
class Quote:
    """Котировка актива: последняя цена (в $) и изменение за сутки в %."""

    price: Decimal
    change_24h: Decimal | None = None


@dataclass(frozen=True)
class CandleData:
    """Одна свеча: время открытия (UTC) и цены OHLC, объём."""

    timestamp: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal = Decimal(0)


class SourceUnavailable(Exception):
    """Источник не ответил или ответил не тем, что ожидалось."""


# ---------- Базовые классы ----------

class HttpSource:
    """Общее для всех внешних API: GET-запрос с таймаутом и единый тип ошибки."""

    name = "base"
    timeout = 15  # секунд на запрос

    def _get_json(self, url, **params):
        """GET-запрос к API. Любая сетевая ошибка превращается в SourceUnavailable,
        чтобы вызывающий код ловил одно исключение, а не десяток разных."""
        try:
            resp = requests.get(url, params=params, timeout=self.timeout)
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as exc:
            raise SourceUnavailable(f"{self.name}: {exc}") from exc

    def __str__(self):
        return self.name


# Ошибки разбора ответа: API вернул JSON не того формата, что ожидали
PARSE_ERRORS = (KeyError, IndexError, TypeError, ValueError, ArithmeticError, StopIteration)


class PriceSource(HttpSource, ABC):
    """Абстрактный источник котировок и свечей.

    Наследник обязан реализовать _load_quotes() и _load_candles().
    Публичные методы fetch_quotes() и fetch_candles() — шаблонные:
    они проверяют, поддерживается ли актив, вызывают шаг наследника
    и пишут в журнал результат.
    """

    def supports(self, asset):
        """Умеет ли источник работать с этим активом. По умолчанию — со всеми."""
        return True

    def fetch_quotes(self, assets):
        """Котировки для списка активов: {символ: Quote}.

        Активы, которые источник не поддерживает, молча пропускаются.
        """
        supported = [a for a in assets if self.supports(a)]
        if not supported:
            return {}
        try:
            quotes = self._load_quotes(supported)
        except PARSE_ERRORS as exc:
            raise SourceUnavailable(f"{self.name}: неожиданный формат ответа ({exc!r})") from exc
        logger.info("%s: получено котировок %d из %d", self.name, len(quotes), len(supported))
        return quotes

    def fetch_candles(self, asset, interval, limit=200):
        """Свечи актива за интервал ('1h' или '1d'), от старых к новым."""
        if not self.supports(asset):
            raise SourceUnavailable(f"{self.name} не поддерживает {asset.symbol}")
        try:
            candles = self._load_candles(asset, interval, limit)
        except PARSE_ERRORS as exc:
            raise SourceUnavailable(f"{self.name}: неожиданный формат ответа ({exc!r})") from exc
        logger.debug("%s: %s %s — свечей %d", self.name, asset.symbol, interval, len(candles))
        return candles

    @abstractmethod
    def _load_quotes(self, assets):
        """Шаг шаблонного метода: запросить и разобрать котировки."""

    @abstractmethod
    def _load_candles(self, asset, interval, limit):
        """Шаг шаблонного метода: запросить и разобрать свечи."""


# ---------- Binance ----------

class BinanceSource(PriceSource):
    """Binance: основной источник крипты. Не работает из дата-центров США (ответ 451)."""

    name = "Binance"
    _api = "https://api.binance.com/api/v3"

    def _load_quotes(self, assets):
        # один пачечный запрос на все активы: symbols=["BTCUSDT","ETHUSDT"]
        symbols = ",".join(f'"{a.ticker}"' for a in assets)
        data = self._get_json(f"{self._api}/ticker/24hr", symbols=f"[{symbols}]")
        by_ticker = {row["symbol"]: row for row in data}
        return {
            a.symbol: Quote(
                price=Decimal(by_ticker[a.ticker]["lastPrice"]),
                change_24h=Decimal(by_ticker[a.ticker]["priceChangePercent"]),
            )
            for a in assets if a.ticker in by_ticker
        }

    def _load_candles(self, asset, interval, limit):
        rows = self._get_json(f"{self._api}/klines", symbol=asset.ticker, interval=interval, limit=limit)
        # строка: [время открытия в мс, open, high, low, close, volume, ...]
        return [
            CandleData(
                timestamp=datetime.fromtimestamp(row[0] / 1000, tz=timezone.utc),
                open=Decimal(row[1]), high=Decimal(row[2]), low=Decimal(row[3]),
                close=Decimal(row[4]), volume=Decimal(row[5]),
            )
            for row in rows
        ]


# ---------- Kraken ----------

class KrakenSource(PriceSource):
    """Kraken: запасной источник крипты. Торгует не всеми монетами (нет BNB)."""

    name = "Kraken"
    _api = "https://api.kraken.com/0/public"
    # символ -> (пара для запроса, код пары в ответе). XBT — так Kraken называет биткоин.
    _pairs = {
        "BTC": ("XBTUSD", "XXBTZUSD"),
        "ETH": ("ETHUSD", "XETHZUSD"),
        "SOL": ("SOLUSD", "SOLUSD"),
        "ADA": ("ADAUSD", "ADAUSD"),
    }
    _intervals = {"1h": 60, "1d": 1440}  # интервал в минутах

    def supports(self, asset):
        return asset.symbol in self._pairs

    def _load_quotes(self, assets):
        pairs = ",".join(self._pairs[a.symbol][0] for a in assets)
        result = self._get_json(f"{self._api}/Ticker", pair=pairs)["result"]
        quotes = {}
        for asset in assets:
            request_code, response_code = self._pairs[asset.symbol]
            data = result.get(response_code) or result.get(request_code)
            if not data:
                continue
            price = Decimal(data["c"][0])  # c = [последняя цена, объём]
            day_open = Decimal(data["o"])  # цена открытия дня (UTC)
            change = ((price - day_open) / day_open * 100).quantize(Decimal("0.01"))
            quotes[asset.symbol] = Quote(price=price, change_24h=change)
        return quotes

    def _load_candles(self, asset, interval, limit):
        pair = self._pairs[asset.symbol][0]
        result = self._get_json(f"{self._api}/OHLC", pair=pair, interval=self._intervals[interval])["result"]
        rows = next(v for k, v in result.items() if k != "last")  # в ответе одна пара + поле last
        # строка: [время в секундах, open, high, low, close, vwap, volume, count]
        return [
            CandleData(
                timestamp=datetime.fromtimestamp(int(row[0]), tz=timezone.utc),
                open=Decimal(row[1]), high=Decimal(row[2]), low=Decimal(row[3]),
                close=Decimal(row[4]), volume=Decimal(row[6]),
            )
            for row in rows[-limit:]
        ]


# ---------- Frankfurter (валюты) ----------

class FrankfurterSource(PriceSource):
    """Frankfurter: курсы валют по данным ЕЦБ. Только дневные данные, без объёма."""

    name = "Frankfurter"
    _api = "https://api.frankfurter.app"

    def _rates(self, asset, days):
        """{дата: курс} за последние `days` дней, отсортировано по дате."""
        base, quote = asset.ticker[:3], asset.ticker[3:]  # EURUSD -> EUR, USD
        end = date.today()
        data = self._get_json(f"{self._api}/{end - timedelta(days=days)}..{end}", **{"from": base, "to": quote})
        return sorted((day, Decimal(str(rates[quote]))) for day, rates in data["rates"].items())

    def _load_quotes(self, assets):
        quotes = {}
        for asset in assets:
            rates = self._rates(asset, days=7)  # неделя — с запасом на выходные, когда ЕЦБ не публикует курс
            if not rates:
                continue
            price = rates[-1][1]
            change = None
            if len(rates) >= 2:
                change = ((price - rates[-2][1]) / rates[-2][1] * 100).quantize(Decimal("0.01"))
            quotes[asset.symbol] = Quote(price=price, change_24h=change)
        return quotes

    def _load_candles(self, asset, interval, limit):
        # у курса ЕЦБ одна цифра в день, поэтому open = high = low = close
        return [
            CandleData(
                timestamp=datetime.fromisoformat(day).replace(tzinfo=timezone.utc),
                open=price, high=price, low=price, close=price,
            )
            for day, price in self._rates(asset, days=limit)
        ]


# ---------- Цепочка источников ----------

class FallbackSource(PriceSource):
    """Источник-цепочка: опрашивает вложенные источники по очереди, пока один не ответит.

    Снаружи выглядит как обычный PriceSource, поэтому services.py
    работает с ним так же, как с одиночным Binance. Шаблонные методы
    fetch_quotes/fetch_candles унаследованы как есть, а шаги
    _load_quotes/_load_candles передают запрос по цепочке.
    """

    def __init__(self, *sources):
        self._sources = list(sources)
        self.name = " → ".join(s.name for s in self._sources)

    def supports(self, asset):
        return any(s.supports(asset) for s in self._sources)

    def _load_quotes(self, assets):
        return self._first_successful(lambda s: s.fetch_quotes(assets), "котировки")

    def _load_candles(self, asset, interval, limit):
        candidates = [s for s in self._sources if s.supports(asset)]
        return self._first_successful(
            lambda s: s.fetch_candles(asset, interval, limit), f"свечи {asset.symbol} {interval}", candidates
        )

    def _first_successful(self, call, what, sources=None):
        """Вызывает call(источник) по очереди, пока какой-то источник не ответит.

        Ошибки пишутся в журнал как WARNING. Если не ответил никто —
        SourceUnavailable со всеми причинами сразу.
        """
        errors = []
        for source in sources if sources is not None else self._sources:
            try:
                return call(source)
            except SourceUnavailable as exc:
                logger.warning("%s недоступен (%s), пробуем следующий источник", source.name, exc)
                errors.append(str(exc))
        raise SourceUnavailable(f"{what}: все источники недоступны ({'; '.join(errors)})")


# ---------- Курс валют Нацбанка РБ ----------

class NbrbRateSource(HttpSource):
    """Официальный курс доллара к белорусскому рублю (api.nbrb.by)."""

    name = "НБРБ"
    _api = "https://api.nbrb.by/exrates/rates"

    def fetch_usd_rate(self):
        """Сколько BYN стоит 1 USD.

        Ответ: {"Cur_Scale": 1, "Cur_OfficialRate": 3.0061, ...}. Cur_Scale — за сколько
        единиц валюты указан курс (у доллара 1), поэтому делим на него.
        """
        data = self._get_json(f"{self._api}/USD", parammode=2)
        try:
            return Decimal(str(data["Cur_OfficialRate"])) / Decimal(data["Cur_Scale"])
        except PARSE_ERRORS as exc:
            raise SourceUnavailable(f"{self.name}: неожиданный формат ответа ({exc!r})") from exc


# ---------- Фабрика ----------

def source_for(asset_type):
    """Простая фабрика: источник данных для типа актива ('crypto' или 'forex')."""
    if asset_type == "forex":
        return FrankfurterSource()
    return FallbackSource(BinanceSource(), KrakenSource())
