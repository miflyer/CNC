from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from market.models import Asset
from trading.models import Order
from trading.services import execute_market_order


class PortfolioViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="Birzha#2026")
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )
        self.client.force_login(self.user)

    def test_equity_and_pnl_after_price_change(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"))  # -1000 $
        self.asset.current_price = Decimal("150")  # актив подорожал на 50 %
        self.asset.save()

        ctx = self.client.get(reverse("portfolio")).context
        self.assertEqual(ctx["summary"].positions_value, Decimal("1500.00"))
        self.assertEqual(ctx["summary"].equity, Decimal("10500.00"))  # 9000 денег + 1500 в активе
        self.assertEqual(ctx["summary"].pnl, Decimal("500.00"))
        self.assertEqual(ctx["summary"].pnl_percent, Decimal("5.00"))
        self.assertEqual(ctx["rows"][0]["pnl"], Decimal("500.00"))

    def test_allocation_shares_sum_to_100(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("25"))  # 2500 из 10000
        ctx = self.client.get(reverse("portfolio")).context
        self.assertEqual(ctx["rows"][0]["share"], Decimal("25.0"))
        self.assertEqual(ctx["cash_share"], Decimal("75.0"))

    def test_empty_portfolio(self):
        resp = self.client.get(reverse("portfolio"))
        self.assertContains(resp, "Позиций пока нет")
        self.assertEqual(resp.context["summary"].pnl, Decimal("0"))


class HistoryViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="Birzha#2026")
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )
        self.client.force_login(self.user)

    def test_history_shows_trades(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"))
        resp = self.client.get(reverse("history"))
        self.assertEqual(len(resp.context["page_obj"]), 1)
        self.assertContains(resp, "Покупка")

    def test_history_is_paginated_by_20(self):
        for _ in range(25):
            execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("0.1"))
        self.assertEqual(len(self.client.get(reverse("history")).context["page_obj"]), 20)
        self.assertEqual(len(self.client.get(reverse("history"), {"page": 2}).context["page_obj"]), 5)

    def test_history_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("history")).status_code, 302)


class LeaderboardTests(TestCase):
    def test_sorted_by_equity_and_marks_current_user(self):
        asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )
        winner = User.objects.create_user(username="winner", password="Birzha#2026")
        loser = User.objects.create_user(username="loser", password="Birzha#2026")
        execute_market_order(winner, asset.pk, Order.Side.BUY, Decimal("10"))
        execute_market_order(loser, asset.pk, Order.Side.BUY, Decimal("10"))
        # winner продал дороже, loser остался с подешевевшим активом
        asset.current_price = Decimal("200")
        asset.save()
        execute_market_order(winner, asset.pk, Order.Side.SELL, Decimal("10"))
        asset.current_price = Decimal("50")
        asset.save()

        self.client.force_login(loser)
        rows = self.client.get(reverse("leaderboard")).context["rows"]
        self.assertEqual([r["username"] for r in rows], ["winner", "loser"])
        self.assertEqual(rows[0]["pnl"], Decimal("1000.00"))
        self.assertEqual(rows[1]["pnl"], Decimal("-500.00"))
        self.assertTrue(rows[1]["is_me"])
        self.assertFalse(rows[0]["is_me"])


class HistoryExportTests(TestCase):
    """Выгрузка истории сделок: JSON, XML, двоичный формат (portfolio/serializers.py)."""

    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="Birzha#2026")
        asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )
        execute_market_order(self.user, asset.pk, Order.Side.BUY, Decimal("2.5"))
        self.client.force_login(self.user)

    def download(self, fmt):
        return self.client.get(reverse("history_export", args=[fmt]))

    def test_json_export(self):
        resp = self.download("json")
        self.assertEqual(resp["Content-Type"], "application/json")
        self.assertIn('attachment; filename="trades_trader_', resp["Content-Disposition"])
        trades = resp.json()["trades"]
        self.assertEqual(trades[0]["asset"], "TEST")
        self.assertEqual(trades[0]["quantity"], "2.5")
        self.assertEqual(trades[0]["total"], "250.00")

    def test_xml_export(self):
        resp = self.download("xml")
        self.assertEqual(resp["Content-Type"], "application/xml")
        self.assertIn(b"<asset>TEST</asset>", resp.content)

    def test_all_formats_round_trip(self):
        """Сериализация -> десериализация возвращает те же данные во всех форматах."""
        from portfolio.serializers import SERIALIZERS, get_serializer
        from trading.models import Trade

        trades = list(Trade.objects.filter(user=self.user))
        expected = [get_serializer("json").to_record(t) for t in trades]
        for fmt in SERIALIZERS:
            with self.subTest(fmt=fmt):
                serializer = get_serializer(fmt)
                self.assertEqual(serializer.load(serializer.serialize(trades)), expected)

    def test_unknown_format_404(self):
        self.assertEqual(self.download("csv").status_code, 404)

    def test_export_requires_login(self):
        self.client.logout()
        self.assertEqual(self.download("json").status_code, 302)

    def test_only_own_trades_exported(self):
        User.objects.create_user(username="other", password="Birzha#2026")
        self.client.force_login(User.objects.get(username="other"))
        self.assertEqual(self.download("json").json()["trades"], [])


class EquityWithReservesTests(TestCase):
    """Лимитная заявка не должна уменьшать капитал: деньги/актив просто в резерве."""

    def setUp(self):
        from trading.services import place_limit_order

        self.place_limit_order = place_limit_order
        self.user = User.objects.create_user(username="trader", password="Birzha#2026")
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )
        self.client.force_login(self.user)

    def test_limit_buy_keeps_equity(self):
        self.place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("50"), Decimal("90"))  # резерв 4500
        ctx = self.client.get(reverse("portfolio")).context
        self.assertEqual(ctx["summary"].cash, Decimal("5500.00"))
        self.assertEqual(ctx["summary"].reserved_cash, Decimal("4500.00"))
        self.assertEqual(ctx["summary"].equity, Decimal("10000.00"))
        self.assertEqual(ctx["summary"].pnl, Decimal("0"))

    def test_limit_sell_keeps_equity(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"))
        self.place_limit_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("10"), Decimal("150"))
        ctx = self.client.get(reverse("portfolio")).context
        self.assertEqual(ctx["summary"].positions_value, Decimal("1000.00"))  # актив всё ещё наш
        self.assertEqual(ctx["summary"].equity, Decimal("10000.00"))

    def test_leaderboard_counts_reserves(self):
        self.place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("50"), Decimal("90"))
        rows = self.client.get(reverse("leaderboard")).context["rows"]
        self.assertEqual(rows[0]["equity"], Decimal("10000.00"))
