"""Подсказка «куда пойдёт график» — простая учебная эвристика, а не прогноз.

Идея (возврат к средней):
  1. Берём среднюю цену закрытия за последние 20 свечей — SMA20.
  2. Смотрим, на сколько процентов текущая цена от неё отклонилась.
  3. Цена сильно НИЖЕ средней (резко упала)  -> скорее всего отскочит вверх -> ПОКУПАТЬ.
     Цена сильно ВЫШЕ средней (резко выросла) -> скорее всего откатится вниз  -> ПРОДАВАТЬ.
     Иначе                                    -> ДЕРЖАТЬ, а направление берём по короткому тренду.

Порог у крипты больше, чем у валют: биткоин за день легко ходит на 2–3 %,
а евро/доллар — на десятые доли процента.
"""

from decimal import Decimal

SMA_PERIOD = 20
TREND_LOOKBACK = 5  # тренд: сравниваем последнюю цену с ценой 5 свечей назад
MIN_CANDLES = 5  # меньше — данных для вывода нет

BUY, SELL, HOLD = "buy", "sell", "hold"
UP, DOWN, FLAT = "up", "down", "flat"

# порог отклонения от средней, %
THRESHOLDS = {
    "crypto": Decimal("2"),
    "forex": Decimal("0.5"),
}


def sma(values, period=SMA_PERIOD):
    """Простая скользящая средняя по последним `period` значениям."""
    window = list(values)[-period:]
    if not window:
        return None
    return sum(window, Decimal(0)) / len(window)


def short_trend(values, lookback=TREND_LOOKBACK, threshold=Decimal("0.1")):
    """Куда цена шла последние свечи: up / down / flat (изменение меньше 0.1 % — flat)."""
    values = list(values)
    if len(values) < 2:
        return FLAT
    start = values[-lookback] if len(values) >= lookback else values[0]
    if start == 0:
        return FLAT
    change = (values[-1] - start) / start * 100
    if change > threshold:
        return UP
    if change < -threshold:
        return DOWN
    return FLAT


def make_signal(price, closes, asset_type):
    """Сигнал по текущей цене и истории закрытий (от старых к новым).

    Возвращает словарь:
      action    — buy / sell / hold
      forecast  — up / down / flat, куда вероятнее пойдёт график
      deviation — отклонение цены от SMA20 в %
      sma       — сама средняя
      enough_data — хватило ли свечей
    """
    closes = [Decimal(c) for c in closes]
    if price is None or len(closes) < MIN_CANDLES:
        return {"action": HOLD, "forecast": FLAT, "deviation": None, "sma": None, "enough_data": False}

    price = Decimal(price)
    average = sma(closes)
    deviation = ((price - average) / average * 100).quantize(Decimal("0.01"))
    threshold = THRESHOLDS.get(asset_type, THRESHOLDS["crypto"])

    if deviation <= -threshold:
        action, forecast = BUY, UP  # сильно упала — ждём отскок
    elif deviation >= threshold:
        action, forecast = SELL, DOWN  # сильно выросла — ждём коррекцию
    else:
        action, forecast = HOLD, short_trend(closes + [price])

    return {
        "action": action,
        "forecast": forecast,
        "deviation": deviation,
        "sma": average,
        "threshold": threshold,
        "candles": min(len(closes), SMA_PERIOD),  # по скольким свечам реально посчитана средняя
        "enough_data": True,
    }


def sparkline_points(values, width=112, height=32, padding=2):
    """Точки для мини-графика <polyline points="..."> в таблице рынка.

    Нормируем цены в прямоугольник width x height. Ось Y в SVG направлена
    вниз, поэтому максимум цены рисуется сверху (y = padding).
    """
    values = [float(v) for v in values]
    if len(values) < 2:
        return ""
    low, high = min(values), max(values)
    span = (high - low) or 1  # ровная линия, чтобы не делить на ноль
    step = width / (len(values) - 1)
    points = []
    for i, v in enumerate(values):
        x = i * step
        y = padding + (high - v) / span * (height - 2 * padding)
        points.append(f"{x:.1f},{y:.1f}")
    return " ".join(points)
