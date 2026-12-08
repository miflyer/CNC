from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import Mock, patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from market import analysis, services, sources
from market.models import Asset, Candle, CurrencyRate


class MarketPagesTests(TestCase):
    def setUp(self):
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO,
            current_price=Decimal("100"), change_24h=Decimal("1.5"),
        )
        Candle.objects.create(
            asset=self.asset, interval="1d",
            timestamp=datetime(2026, 11, 1, tzinfo=timezone.utc),
            open=90, high=110, low=85, close=100,
        )

    def test_index_page(self):
        resp = self.client.get(reverse("index"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "TEST")

    def test_asset_detail_page(self):
        resp = self.client.get(reverse("asset_detail", args=["TEST"]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Test Coin")

    def test_candles_json_returns_latest_candles(self):
        # свечей больше лимита в 300 — должны вернуться самые свежие, а не самые старые
        for i in range(305):
            Candle.objects.create(
                asset=self.asset, interval="1h",
                timestamp=datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(hours=i),
                open=1, high=1, low=1, close=i,
            )
        payload = self.client.get(reverse("asset_candles", args=["TEST"]), {"interval": "1h"}).json()
        self.assertEqual(len(payload["candles"]), 300)
        self.assertEqual(payload["candles"][-1]["close"], 304.0)
        self.assertLess(payload["candles"][0]["time"], payload["candles"][-1]["time"])

    def test_unknown_asset_404(self):
        self.assertEqual(self.client.get(reverse("asset_detail", args=["NOPE"])).status_code, 404)

    def test_price_update_trigger_requires_token(self):
        resp = self.client.get(reverse("price_update_trigger", args=["wrong-token"]))
        self.assertEqual(resp.status_code, 403)

    def test_candles_json(self):
        resp = self.client.get(reverse("asset_candles", args=["TEST"]), {"interval": "1d"})
        self.assertEqual(resp.status_code, 200)
        payload = resp.json()
        self.assertEqual(len(payload["candles"]), 1)
        self.assertEqual(payload["candles"][0]["close"], 100.0)

    def test_prices_json(self):
        resp = self.client.get(reverse("prices"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["TEST"]["price"], "100")

    def test_leaderboard_page(self):
        resp = self.client.get(reverse("leaderboard"))
        self.assertEqual(resp.status_code, 200)

    def test_portfolio_requires_login(self):
        resp = self.client.get(reverse("portfolio"))
        self.assertEqual(resp.status_code, 302)

    def test_portfolio_for_logged_in(self):
        user = User.objects.create_user(username="viewer", password="pass12345")
        self.client.force_login(user)
        resp = self.client.get(reverse("portfolio"))
        self.assertEqual(resp.status_code, 200)
        # 10 000 $ по запасному курсу 3.00 = 30 000 Br
        self.assertContains(resp, "30\u00a0000,00\u00a0Br")


class KrakenFallbackTests(TestCase):
    """Запасной источник крипты: разбор ответов Kraken при мёртвом Binance.

    Сеть мокаем: подменяем requests.get, чтобы тесты не зависели
    от интернета и не долбили чужие API.
    """

    KRAKEN_TICKER = {
        "error": [],
        "result": {
            "XXBTZUSD": {"c": ["50000.0", "1"], "o": "49000.0"},
        },
    }
    KRAKEN_OHLC = {
        "error": [],
        "result": {
            "XXBTZUSD": [
                [1700000000, "10", "12", "9", "11", "10.5", "100", 5],
                [1700003600, "11", "13", "10", "12", "11.5", "200", 7],
            ],
            "last": 1700003600,
        },
    }

    def setUp(self):
        self.btc = Asset.objects.create(
            ticker="BTCUSDT", symbol="BTC", name="Bitcoin",
            asset_type=Asset.AssetType.CRYPTO,
        )

    @patch("market.sources.requests.get")
    def test_quotes_fall_back_to_kraken(self, mock_get):
        binance_resp = Mock()
        binance_resp.raise_for_status.side_effect = sources.requests.HTTPError("451")
        kraken_resp = Mock()
        kraken_resp.json.return_value = self.KRAKEN_TICKER
        mock_get.side_effect = [binance_resp, kraken_resp]

        services.fetch_crypto_quotes([self.btc])

        self.btc.refresh_from_db()
        self.assertEqual(self.btc.current_price, Decimal("50000.0"))
        # изменение с открытия дня: (50000 - 49000) / 49000 * 100 = 2.04%
        self.assertEqual(self.btc.change_24h, Decimal("2.04"))

    @patch("market.sources.requests.get")
    def test_candles_fall_back_to_kraken(self, mock_get):
        binance_resp = Mock()
        binance_resp.raise_for_status.side_effect = sources.requests.HTTPError("451")
        kraken_resp = Mock()
        kraken_resp.json.return_value = self.KRAKEN_OHLC
        mock_get.side_effect = [binance_resp, kraken_resp]

        services.fetch_crypto_candles(self.btc, "1h")

        candles = list(self.btc.candles.filter(interval="1h").order_by("timestamp"))
        self.assertEqual(len(candles), 2)
        self.assertEqual(candles[0].open, Decimal("10"))
        self.assertEqual(candles[1].close, Decimal("12"))


class SignalAnalysisTests(TestCase):
    """Подсказка «покупать / продавать / держать» (market/analysis.py)."""

    FLAT = [Decimal("100")] * 20  # 20 свечей по 100 -> средняя 100

    def test_sma(self):
        self.assertEqual(analysis.sma([Decimal(1), Decimal(2), Decimal(3)]), Decimal(2))
        self.assertIsNone(analysis.sma([]))

    def test_sma_uses_only_last_period(self):
        values = [Decimal(1000)] + [Decimal(10)] * 20  # старое значение 1000 в окно не попадает
        self.assertEqual(analysis.sma(values), Decimal(10))

    def test_strong_drop_means_buy(self):
        signal = analysis.make_signal(Decimal("95"), self.FLAT, "crypto")  # -5 % от средней
        self.assertEqual(signal["action"], analysis.BUY)
        self.assertEqual(signal["forecast"], analysis.UP)
        self.assertEqual(signal["deviation"], Decimal("-5.00"))

    def test_strong_rise_means_sell(self):
        signal = analysis.make_signal(Decimal("105"), self.FLAT, "crypto")
        self.assertEqual(signal["action"], analysis.SELL)
        self.assertEqual(signal["forecast"], analysis.DOWN)

    def test_small_move_means_hold(self):
        signal = analysis.make_signal(Decimal("101"), self.FLAT, "crypto")  # +1 % < порога 2 %
        self.assertEqual(signal["action"], analysis.HOLD)

    def test_forex_threshold_is_lower(self):
        # +1 % для крипты — шум, а для валютной пары — уже сильное движение
        self.assertEqual(analysis.make_signal(Decimal("101"), self.FLAT, "forex")["action"], analysis.SELL)

    def test_hold_uses_short_trend_for_forecast(self):
        closes = [Decimal(100 + i * 0.05) for i in range(20)]  # плавно растёт
        signal = analysis.make_signal(closes[-1], closes, "crypto")
        self.assertEqual(signal["action"], analysis.HOLD)
        self.assertEqual(signal["forecast"], analysis.UP)

    def test_not_enough_data(self):
        signal = analysis.make_signal(Decimal("100"), [Decimal("100")] * 3, "crypto")
        self.assertFalse(signal["enough_data"])
        self.assertEqual(signal["action"], analysis.HOLD)

    def test_no_price(self):
        self.assertFalse(analysis.make_signal(None, self.FLAT, "crypto")["enough_data"])

    def test_sparkline_points(self):
        points = analysis.sparkline_points([1, 2, 3], width=100, height=10, padding=0).split()
        self.assertEqual(points, ["0.0,10.0", "50.0,5.0", "100.0,0.0"])  # максимум — сверху
        self.assertEqual(analysis.sparkline_points([5]), "")  # из одной точки линию не построить


class SignalPagesTests(TestCase):
    """Подсказка на страницах: таблица рынка, страница актива, JSON для автообновления."""

    def setUp(self):
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("80"), change_24h=Decimal("-20"),
        )
        for hour in range(20):  # 20 часовых свечей по 100, а текущая цена 80 -> сильное падение
            Candle.objects.create(
                asset=self.asset, interval="1h",
                timestamp=datetime(2026, 11, 1, hour, tzinfo=timezone.utc),
                open=100, high=100, low=100, close=100,
            )

    def test_detail_shows_buy_hint(self):
        resp = self.client.get(reverse("asset_detail", args=["TEST"]))
        self.assertContains(resp, "Цена сильно упала ниже средней")
        self.assertContains(resp, "signal is-buy")

    def test_signal_json(self):
        resp = self.client.get(reverse("asset_signal", args=["TEST"]))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["action"], "buy")
        self.assertEqual(data["forecast"], "up")
        self.assertIn("Покупать", data["html"])

    def test_index_shows_signal_badge(self):
        resp = self.client.get(reverse("index"))
        self.assertContains(resp, "Покупать")


class CurrencyDisplayTests(TestCase):
    """Цены в BYN на русском и в $ на английском."""

    def setUp(self):
        CurrencyRate.objects.create(code="BYN", rate=Decimal("3"))
        Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("1000"), change_24h=Decimal("1"),
        )

    def test_russian_page_shows_byn(self):
        resp = self.client.get(reverse("index"))
        self.assertContains(resp, "3\u00a0000,00\u00a0Br")  # 1000 $ * 3

    def test_english_page_shows_usd(self):
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        resp = self.client.get(reverse("index"))
        self.assertContains(resp, "$1,000.00")


class NbrbRateTests(TestCase):
    @patch("market.sources.requests.get")
    def test_fetch_byn_rate_saves_rate(self, mock_get):
        mock_get.return_value.json.return_value = {
            "Cur_Abbreviation": "USD", "Cur_Scale": 1, "Cur_OfficialRate": 3.0061,
        }
        rate = services.fetch_byn_rate()
        self.assertEqual(rate, Decimal("3.0061"))
        self.assertEqual(CurrencyRate.objects.get(code="BYN").rate, Decimal("3.0061"))

    @patch("market.sources.requests.get")
    def test_rate_is_divided_by_scale(self, mock_get):
        mock_get.return_value.json.return_value = {"Cur_Scale": 100, "Cur_OfficialRate": 300.61}
        self.assertEqual(services.fetch_byn_rate(), Decimal("3.0061"))


class PriceSourceHierarchyTests(TestCase):
    """Иерархия источников (market/sources.py): абстракция, полиморфизм, цепочка."""

    def setUp(self):
        self.btc = Asset.objects.create(ticker="BTCUSDT", symbol="BTC", name="Bitcoin", asset_type="crypto")
        self.bnb = Asset.objects.create(ticker="BNBUSDT", symbol="BNB", name="BNB", asset_type="crypto")

    def test_base_class_is_abstract(self):
        with self.assertRaises(TypeError):
            sources.PriceSource()  # нельзя создать объект абстрактного класса

    def test_all_sources_share_interface(self):
        for source in (sources.BinanceSource(), sources.KrakenSource(), sources.FrankfurterSource()):
            with self.subTest(source=source.name):
                self.assertIsInstance(source, sources.PriceSource)
                self.assertTrue(callable(source.fetch_quotes))

    def test_kraken_supports_only_its_pairs(self):
        kraken = sources.KrakenSource()
        self.assertTrue(kraken.supports(self.btc))
        self.assertFalse(kraken.supports(self.bnb))  # BNB на Kraken нет
        self.assertEqual(kraken.fetch_quotes([self.bnb]), {})  # неподдерживаемые пропускаются без запроса

    def test_factory_returns_right_source(self):
        self.assertIsInstance(sources.source_for("forex"), sources.FrankfurterSource)
        crypto = sources.source_for("crypto")
        self.assertIsInstance(crypto, sources.FallbackSource)
        self.assertEqual(crypto.name, "Binance → Kraken")

    def test_fallback_uses_next_source(self):
        class Broken(sources.PriceSource):
            name = "Broken"

            def _load_quotes(self, assets):
                raise sources.SourceUnavailable("нет связи")

            def _load_candles(self, asset, interval, limit):
                raise sources.SourceUnavailable("нет связи")

        class Fixed(Broken):
            name = "Fixed"

            def _load_quotes(self, assets):
                return {a.symbol: sources.Quote(price=Decimal("1")) for a in assets}

        chain = sources.FallbackSource(Broken(), Fixed())
        with self.assertLogs("market.sources", level="WARNING") as logs:
            quotes = chain.fetch_quotes([self.btc])
        self.assertEqual(quotes["BTC"].price, Decimal("1"))
        self.assertIn("Broken недоступен", logs.output[0])

    def test_fallback_raises_when_all_fail(self):
        class Broken(sources.PriceSource):
            name = "Broken"

            def _load_quotes(self, assets):
                raise sources.SourceUnavailable("нет связи")

            def _load_candles(self, asset, interval, limit):
                raise sources.SourceUnavailable("нет связи")

        with self.assertRaises(sources.SourceUnavailable):
            sources.FallbackSource(Broken(), Broken()).fetch_quotes([self.btc])

    @patch("market.sources.requests.get")
    def test_binance_adapter_parses_response(self, mock_get):
        mock_get.return_value.json.return_value = [
            {"symbol": "BTCUSDT", "lastPrice": "65000.5", "priceChangePercent": "-1.25"},
        ]
        quotes = sources.BinanceSource().fetch_quotes([self.btc])
        self.assertEqual(quotes["BTC"], sources.Quote(price=Decimal("65000.5"), change_24h=Decimal("-1.25")))

    @patch("market.sources.requests.get")
    def test_update_market_data_collects_errors(self, mock_get):
        """Если все API лежат, обновление не падает, а возвращает список ошибок и пишет их в журнал."""
        mock_get.side_effect = sources.requests.ConnectionError("offline")
        with self.assertLogs("market.services", level="ERROR"):
            errors = services.update_market_data()
        self.assertTrue(any("котировки крипты" in e for e in errors))
        self.assertTrue(any("курс BYN" in e for e in errors))


class CandleUpdateTests(TestCase):
    def test_open_candle_is_updated_not_frozen(self):
        """Незакрытая свеча приходит повторно с новой ценой — в базе должна обновиться."""
        asset = Asset.objects.create(ticker="BTCUSDT", symbol="BTC", name="Bitcoin", asset_type="crypto")
        ts = datetime(2026, 11, 29, 13, tzinfo=timezone.utc)
        first = sources.CandleData(ts, Decimal(100), Decimal(101), Decimal(99), Decimal(100))
        later = sources.CandleData(ts, Decimal(100), Decimal(110), Decimal(98), Decimal(108))
        services.save_candles(asset, "1h", [first])
        services.save_candles(asset, "1h", [later])
        candle = Candle.objects.get(asset=asset, interval="1h", timestamp=ts)
        self.assertEqual((candle.high, candle.low, candle.close), (Decimal(110), Decimal(98), Decimal(108)))
        self.assertEqual(Candle.objects.count(), 1)


class SourceRobustnessTests(TestCase):
    @patch("market.sources.requests.get")
    def test_unexpected_json_becomes_source_unavailable(self, mock_get):
        """API ответил, но не в том формате — это «источник недоступен», а не падение обновления."""
        asset = Asset.objects.create(ticker="BTCUSDT", symbol="BTC", name="Bitcoin", asset_type="crypto")
        mock_get.return_value.json.return_value = {"error": "something changed"}
        with self.assertRaises(sources.SourceUnavailable):
            sources.BinanceSource().fetch_quotes([asset])

    def test_fallback_has_no_unimplemented_steps(self):
        chain = sources.source_for("crypto")
        self.assertTrue(callable(chain._load_quotes))
        self.assertIsInstance(sources.NbrbRateSource(), sources.HttpSource)


class PriceTriggerTokenTests(TestCase):
    def test_non_ascii_token_is_forbidden_not_500(self):
        resp = self.client.get("/update-prices/тест/")
        self.assertEqual(resp.status_code, 403)
