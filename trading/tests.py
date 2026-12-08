from decimal import Decimal

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.test import TestCase

from market.models import Asset, CurrencyRate
from trading.models import Order, Position, Trade
from trading.services import (
    cancel_order,
    execute_market_order,
    place_limit_order,
    process_pending_limit_orders,
)

# Примечание про параллельность: защита от двойной траты здесь —
# select_for_update() + transaction.atomic() в services.py. SQLite не эмулирует
# параллельные транзакции честно, поэтому многопоточный тест был бы нестабильным;
# корректность локов проверяется на PostgreSQL в проде. Здесь проверяем логику.


class TradingServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="pass12345")
        # кошелёк создаётся автоматически — см. accounts/signals.py
        self.wallet = self.user.wallet
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )

    def test_buy_reduces_wallet_and_creates_position(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"))

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("9000.00"))  # 10 шт. по 100$

        position = Position.objects.get(user=self.user, asset=self.asset)
        self.assertEqual(position.quantity, Decimal("10.00000000"))
        self.assertEqual(position.avg_price, Decimal("100"))

        self.assertEqual(Trade.objects.count(), 1)
        self.assertEqual(Order.objects.get().status, Order.Status.EXECUTED)

    def test_buy_with_insufficient_funds_rejected(self):
        with self.assertRaises(ValidationError):
            execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("200"))
        # деньги не тронуты
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("10000.00"))
        self.assertEqual(Trade.objects.count(), 0)

    def test_sell_without_position_rejected(self):
        with self.assertRaises(ValidationError):
            execute_market_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("1"))

    def test_avg_price_is_weighted(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"))
        self.asset.current_price = Decimal("200")
        self.asset.save()
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"))

        position = Position.objects.get(user=self.user, asset=self.asset)
        self.assertEqual(position.avg_price, Decimal("150"))  # (10*100 + 10*200) / 20

    def test_sell_all_zeroes_position(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("5"))
        execute_market_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("5"))

        position = Position.objects.get(user=self.user, asset=self.asset)
        self.assertEqual(position.quantity, Decimal("0"))
        self.assertEqual(position.avg_price, Decimal("0"))

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("10000.00"))

    def test_cannot_sell_more_than_available(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("5"))
        with self.assertRaises(ValidationError):
            execute_market_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("6"))

    def test_limit_buy_reserves_funds(self):
        place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"), Decimal("90"))
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("9100.00"))  # зарезервировано 900

    def test_limit_buy_executes_when_price_crosses(self):
        order = place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"), Decimal("90"))

        # цена выше лимита — не исполняется
        process_pending_limit_orders()
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)

        # цена упала до лимита — исполняется
        self.asset.current_price = Decimal("89")
        self.asset.save()
        executed = process_pending_limit_orders()
        self.assertEqual(executed, 1)

        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXECUTED)

        position = Position.objects.get(user=self.user, asset=self.asset)
        self.assertEqual(position.quantity, Decimal("10"))
        self.assertEqual(position.avg_price, Decimal("90"))

        # резерв превратился в актив — деньги не возвращаются
        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("9100.00"))

    def test_cancel_limit_buy_returns_reserve(self):
        order = place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"), Decimal("90"))
        cancel_order(self.user, order.pk)

        self.wallet.refresh_from_db()
        self.assertEqual(self.wallet.balance, Decimal("10000.00"))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)

    def test_limit_sell_reserves_asset_then_executes(self):
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"))
        order = place_limit_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("5"), Decimal("120"))

        # актив зарезервирован: всего 10, из них 5 в заявке, свободно 5
        position = Position.objects.get(user=self.user, asset=self.asset)
        self.assertEqual(position.quantity, Decimal("10"))
        self.assertEqual(position.reserved_quantity, Decimal("5"))
        self.assertEqual(position.available, Decimal("5"))

        self.asset.current_price = Decimal("121")
        self.asset.save()
        process_pending_limit_orders()

        self.wallet.refresh_from_db()
        # потратили 1000 на покупку, получили 5*120 = 600 с продажи
        self.assertEqual(self.wallet.balance, Decimal("9600.00"))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.EXECUTED)

    def test_cannot_cancel_executed_order(self):
        order = place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("10"), Decimal("90"))
        cancel_order(self.user, order.pk)
        with self.assertRaises(ValidationError):
            cancel_order(self.user, order.pk)


class TradeViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="pass12345")
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )

    def test_guest_cannot_trade(self):
        resp = self.client.post("/trade/", {
            "asset": self.asset.pk, "side": "buy",
            "order_type": "market", "quantity": "1",
        })
        self.assertEqual(resp.status_code, 302)  # редирект на страницу входа

    def test_market_buy_via_http(self):
        self.client.force_login(self.user)
        resp = self.client.post("/trade/", {
            "asset": self.asset.pk, "side": "buy", "order_type": "market",
            "quantity": "2",
        })
        self.assertRedirects(resp, "/asset/TEST/")
        self.user.wallet.refresh_from_db()  # объект закэширован на момент создания
        self.assertEqual(self.user.wallet.balance, Decimal("9800.00"))

    def test_invalid_order_shows_error(self):
        self.client.force_login(self.user)
        resp = self.client.post("/trade/", {
            "asset": self.asset.pk, "side": "buy", "order_type": "market",
            "quantity": "999",
        }, follow=True)
        self.assertContains(resp, "Недостаточно средств")
        self.assertEqual(self.user.wallet.balance, Decimal("10000.00"))

    def test_error_message_in_english_with_dollars(self):
        self.client.force_login(self.user)
        self.client.post("/i18n/setlang/", {"language": "en", "next": "/"})
        resp = self.client.post("/trade/", {
            "asset": self.asset.pk, "side": "buy", "order_type": "market",
            "quantity": "999",
        }, follow=True)
        self.assertContains(resp, "Insufficient funds: need $99,900.00")

    def test_limit_price_in_byn_is_converted_to_usd(self):
        """На русском цену лимита вводят в BYN: 300 Br при курсе 3 = 100 $."""
        CurrencyRate.objects.create(code="BYN", rate=Decimal("3"))
        self.client.force_login(self.user)
        self.client.post("/trade/", {
            "asset": self.asset.pk, "side": "buy", "order_type": "limit",
            "quantity": "2", "limit_price": "270",
        })
        order = Order.objects.get()
        self.assertEqual(order.price, Decimal("90"))
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, Decimal("9820.00"))  # зарезервировано 2 * 90 $

    def test_limit_order_without_price_rejected(self):
        self.client.force_login(self.user)
        resp = self.client.post("/trade/", {
            "asset": self.asset.pk, "side": "buy", "order_type": "limit",
            "quantity": "2",
        }, follow=True)
        self.assertContains(resp, "Проверьте данные заявки")
        self.assertEqual(Order.objects.count(), 0)

    def test_cancel_from_portfolio_redirects_back(self):
        self.client.force_login(self.user)
        order = place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"), Decimal("90"))
        resp = self.client.post(f"/orders/{order.pk}/cancel/", {"next": "portfolio"})
        self.assertRedirects(resp, "/portfolio/")
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)

    def test_cannot_cancel_someone_elses_order(self):
        other = User.objects.create_user(username="other", password="pass12345")
        order = place_limit_order(other, self.asset.pk, Order.Side.BUY, Decimal("1"), Decimal("90"))
        self.client.force_login(self.user)
        resp = self.client.post(f"/orders/{order.pk}/cancel/")
        self.assertEqual(resp.status_code, 404)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)


class TradingLoggingTests(TestCase):
    """Сделки и отмены попадают в журнал."""

    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="pass12345")
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )

    def test_market_order_is_logged(self):
        with self.assertLogs("trading.services", level="INFO") as logs:
            execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"))
        self.assertIn("Рыночная сделка", logs.output[0])
        self.assertIn("trader", logs.output[0])

    def test_cancel_is_logged(self):
        order = place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"), Decimal("90"))
        with self.assertLogs("trading.services", level="INFO") as logs:
            cancel_order(self.user, order.pk)
        self.assertIn("отменена", logs.output[0])


class ReserveAndRoundingTests(TestCase):
    """Исправленные ошибки: резерв актива, средняя цена, округление, минимальная сумма."""

    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="pass12345")
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("50000"),
        )

    def set_price(self, value):
        self.asset.current_price = Decimal(value)
        self.asset.save()

    def test_avg_price_survives_cancelled_limit_sell(self):
        """1 шт. по 50k → лимитная продажа → покупка ещё 1 по 60k → отмена продажи.
        Средняя цена должна быть (50k + 60k) / 2 = 55k."""
        self.user.wallet.balance = Decimal("200000")
        self.user.wallet.save()
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"))
        order = place_limit_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("1"), Decimal("70000"))
        self.set_price("60000")
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"))
        cancel_order(self.user, order.pk)

        position = Position.objects.get(user=self.user, asset=self.asset)
        self.assertEqual(position.quantity, Decimal("2"))
        self.assertEqual(position.reserved_quantity, Decimal("0"))
        self.assertEqual(position.avg_price, Decimal("55000"))

    def test_reserved_asset_cannot_be_sold_twice(self):
        self.user.wallet.balance = Decimal("100000")
        self.user.wallet.save()
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"))
        place_limit_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("1"), Decimal("70000"))
        with self.assertRaises(ValidationError):
            execute_market_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("0.5"))

    def test_limit_sell_executes_from_reserve(self):
        self.user.wallet.balance = Decimal("100000")
        self.user.wallet.save()
        execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("1"))
        place_limit_order(self.user, self.asset.pk, Order.Side.SELL, Decimal("1"), Decimal("60000"))
        self.set_price("61000")
        process_pending_limit_orders()
        position = Position.objects.get(user=self.user, asset=self.asset)
        self.assertEqual((position.quantity, position.reserved_quantity, position.avg_price), (0, 0, 0))

    def test_tiny_purchase_is_not_free(self):
        """0.00000008 × 50 000 = 0.004 $: раньше округлялось до 0.00 $ — покупка бесплатно."""
        with self.assertRaises(ValidationError) as ctx:
            execute_market_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("0.00000008"))
        self.assertEqual(ctx.exception.code, "too_small")
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, Decimal("10000"))
        self.assertFalse(Position.objects.filter(quantity__gt=0).exists())

    def test_buy_rounds_up_sell_rounds_down(self):
        from trading.services import buy_cost, sell_proceeds

        self.assertEqual(buy_cost(Decimal("1"), Decimal("1.001")), Decimal("1.01"))
        self.assertEqual(sell_proceeds(Decimal("1"), Decimal("1.009")), Decimal("1.00"))

    def test_cancel_returns_exact_reserve(self):
        self.set_price("1.234567")
        order = place_limit_order(self.user, self.asset.pk, Order.Side.BUY, Decimal("3"), Decimal("1.111111"))
        self.user.wallet.refresh_from_db()
        reserved = Decimal("10000") - self.user.wallet.balance
        self.assertEqual(reserved, Decimal("3.34"))  # 3.333333 → вверх до 3.34
        cancel_order(self.user, order.pk)
        self.user.wallet.refresh_from_db()
        self.assertEqual(self.user.wallet.balance, Decimal("10000"))


class TradeViewErrorTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="trader", password="pass12345")
        self.asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )
        self.client.force_login(self.user)

    def test_specific_form_error_is_shown(self):
        resp = self.client.post("/trade/", {
            "asset": self.asset.pk, "side": "buy", "order_type": "limit", "quantity": "2",
        }, follow=True)
        self.assertContains(resp, "Для лимитной заявки укажите цену")
        self.assertRedirects(resp, "/asset/TEST/")

    def test_bad_asset_redirects_home_instead_of_500(self):
        resp = self.client.post("/trade/", {"asset": 99999, "side": "buy", "order_type": "market", "quantity": "1"})
        self.assertRedirects(resp, "/", fetch_redirect_response=False)
