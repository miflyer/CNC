from django.db import models


class Asset(models.Model):
    """Торгуемый актив: криптовалюта (BTC) или валютная пара (EUR/USD).

    Текущую цену и изменение за сутки обновляет команда update_prices.
    """

    class AssetType(models.TextChoices):
        CRYPTO = "crypto", "Криптовалюта"
        FOREX = "forex", "Валюта"

    ticker = models.CharField(max_length=20, unique=True)  # BTCUSDT — ключ для внешнего API
    symbol = models.CharField(max_length=10, unique=True)  # BTC — для URL и отображения
    name = models.CharField(max_length=100)
    asset_type = models.CharField(max_length=10, choices=AssetType.choices)
    is_active = models.BooleanField(default=True)

    # Котировки (обновляет команда update_prices)
    current_price = models.DecimalField(max_digits=20, decimal_places=8, null=True, blank=True)
    change_24h = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)  # в процентах
    updated_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.symbol} ({self.name})"


class Candle(models.Model):
    """Свеча графика: цены открытия, максимум, минимум и закрытие за интервал (1h или 1d)."""

    asset = models.ForeignKey(Asset, related_name="candles", on_delete=models.CASCADE)
    interval = models.CharField(max_length=5)  # 1h, 1d
    timestamp = models.DateTimeField()  # время открытия свечи, UTC
    open = models.DecimalField(max_digits=20, decimal_places=8)
    high = models.DecimalField(max_digits=20, decimal_places=8)
    low = models.DecimalField(max_digits=20, decimal_places=8)
    close = models.DecimalField(max_digits=20, decimal_places=8)
    volume = models.DecimalField(max_digits=30, decimal_places=8, default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["asset", "interval", "timestamp"], name="unique_candle"),
        ]
        indexes = [models.Index(fields=["asset", "interval", "timestamp"])]
        ordering = ["timestamp"]

    def __str__(self):
        return f"{self.asset.symbol} {self.interval} {self.timestamp:%Y-%m-%d %H:%M}"


class CurrencyRate(models.Model):
    """Курс 1 USD в другой валюте. Сейчас нужен только BYN — для русского интерфейса.

    Обновляется вместе с котировками (market/services.py, fetch_byn_rate).
    """

    code = models.CharField(max_length=3, unique=True)  # BYN
    rate = models.DecimalField(max_digits=12, decimal_places=6)  # сколько BYN за 1 USD
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"1 USD = {self.rate} {self.code}"
