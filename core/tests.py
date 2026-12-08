"""Тесты общих модулей: форматирование валют, переводы, язык, проверка пароля."""

import re
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from core.currency import (
    NBSP,
    format_money,
    format_percent,
    format_price,
    format_quantity,
    get_currency,
    get_usd_byn_rate,
    price_decimals,
)
from core.i18n import EN, t
from core.validators import PasswordStrengthValidator, missing_password_rules
from market.models import CurrencyRate

USD = {"code": "USD", "symbol": "$", "rate": Decimal("1")}
BYN = {"code": "BYN", "symbol": "Br", "rate": Decimal("3")}


class FormatTests(SimpleTestCase):
    """Форматирование чисел и денег для двух языков."""

    def test_money_in_usd_for_english(self):
        self.assertEqual(format_money(Decimal("1234.5"), USD, "en"), "$1,234.50")

    def test_money_in_byn_for_russian(self):
        # 1000 $ * 3 = 3000 Br, пробел-разделитель тысяч и запятая
        self.assertEqual(format_money(Decimal("1000"), BYN, "ru"), f"3{NBSP}000,00{NBSP}Br")

    def test_negative_money(self):
        self.assertEqual(format_money(Decimal("-5"), USD, "en"), "-$5.00")
        self.assertEqual(format_money(Decimal("-5"), BYN, "ru"), f"-15,00{NBSP}Br")

    def test_none_is_dash(self):
        self.assertEqual(format_money(None, USD, "en"), "—")

    def test_price_decimals_depend_on_size(self):
        self.assertEqual(price_decimals(Decimal("90000")), 2)  # BTC
        self.assertEqual(price_decimals(Decimal("1.08")), 4)  # EUR
        self.assertEqual(price_decimals(Decimal("0.35")), 6)  # ADA

    def test_price_uses_more_decimals_for_cheap_assets(self):
        self.assertEqual(format_price(Decimal("1.0812"), USD, "en"), "$1.0812")

    def test_quantity_without_trailing_zeros(self):
        self.assertEqual(format_quantity(Decimal("10.00000000"), "en"), "10")
        self.assertEqual(format_quantity(Decimal("0.50000000"), "ru"), "0,5")

    def test_percent_has_sign(self):
        self.assertEqual(format_percent(Decimal("2.5"), "en"), "+2.50%")
        self.assertEqual(format_percent(Decimal("-1"), "ru"), f"-1,00{NBSP}%")


class CurrencyRateTests(TestCase):
    def test_fallback_rate_when_database_empty(self):
        self.assertEqual(get_usd_byn_rate(), Decimal(settings.DEFAULT_USD_BYN_RATE))

    def test_rate_from_database(self):
        CurrencyRate.objects.create(code="BYN", rate=Decimal("3.0061"))
        self.assertEqual(get_usd_byn_rate(), Decimal("3.0061"))

    def test_currency_depends_on_language(self):
        CurrencyRate.objects.create(code="BYN", rate=Decimal("3.2"))
        self.assertEqual(get_currency("ru")["code"], "BYN")
        self.assertEqual(get_currency("ru")["rate"], Decimal("3.2"))
        self.assertEqual(get_currency("en")["code"], "USD")
        self.assertEqual(get_currency("en")["rate"], Decimal("1"))


class TranslationTests(SimpleTestCase):
    def test_russian_returns_source_text(self):
        self.assertEqual(t("Рынок", "ru"), "Рынок")

    def test_english_uses_dictionary(self):
        self.assertEqual(t("Рынок", "en"), "Market")

    def test_unknown_text_is_returned_as_is(self):
        self.assertEqual(t("Такой строки нет", "en"), "Такой строки нет")

    def test_every_template_string_is_translated(self):
        """Все {% t "..." %} из шаблонов должны быть в словаре EN —
        иначе в английской версии вылезет русский текст."""
        pattern = re.compile(r"""\{%\s*t\s+(["'])(.+?)\1""")
        missing = set()
        for path in Path(settings.BASE_DIR).rglob("*.html"):
            if "venv" in path.parts or "staticfiles" in path.parts:
                continue
            for _, text in pattern.findall(path.read_text(encoding="utf-8")):
                if text not in EN:
                    missing.add(f"{path.name}: {text}")
        self.assertEqual(missing, set(), "Нет перевода для строк")


class LanguageSwitchTests(TestCase):
    def test_russian_by_default_with_byn(self):
        resp = self.client.get(reverse("index"))
        self.assertContains(resp, "Рынок")
        self.assertContains(resp, 'lang="ru"')
        self.assertContains(resp, 'code: "BYN"')

    def test_switch_to_english(self):
        resp = self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        self.assertRedirects(resp, "/", fetch_redirect_response=False)

        resp = self.client.get(reverse("index"))  # cookie сохранилась у клиента
        self.assertContains(resp, "Market")
        self.assertContains(resp, 'lang="en"')
        self.assertContains(resp, 'code: "USD"')

    def test_unknown_language_cookie_falls_back_to_russian(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "de"
        resp = self.client.get(reverse("index"))
        self.assertContains(resp, 'lang="ru"')


class PasswordStrengthTests(SimpleTestCase):
    def setUp(self):
        self.validator = PasswordStrengthValidator()

    def test_strong_password_passes(self):
        self.validator.validate("Birzha#2026")  # не бросает исключение

    def test_cyrillic_letters_count(self):
        self.validator.validate("Пароль#2026")

    def test_missing_rules_are_listed(self):
        self.assertEqual(missing_password_rules("abcdefgh"), ["заглавную букву", "цифру", "спецсимвол (!@#$% и т. п.)"])
        self.assertEqual(missing_password_rules("Abc123!x"), [])

    def test_weak_passwords_rejected(self):
        for weak in ["password", "PASSWORD1", "Password1", "pass!word1"]:
            with self.subTest(password=weak), self.assertRaises(ValidationError):
                self.validator.validate(weak)

    def test_underscore_counts_as_special(self):
        self.validator.validate("Hello_2026")


class ConfirmModalTests(TestCase):
    """Необратимые действия (выход, сделка, отмена заявки) идут через окно подтверждения."""

    def setUp(self):
        from django.contrib.auth.models import User

        from market.models import Asset
        from trading.models import Order
        from trading.services import place_limit_order

        self.user = User.objects.create_user(username="trader", password="Birzha#2026")
        asset = Asset.objects.create(
            ticker="TESTUSDT", symbol="TEST", name="Test Coin",
            asset_type=Asset.AssetType.CRYPTO, current_price=Decimal("100"),
        )
        place_limit_order(self.user, asset.pk, Order.Side.BUY, Decimal("1"), Decimal("90"))
        self.client.force_login(self.user)

    def test_logout_requires_confirmation(self):
        resp = self.client.get(reverse("index"))
        self.assertContains(resp, 'id="confirm-modal"')
        self.assertContains(resp, 'data-confirm-title="Выйти из аккаунта?"')

    def test_trade_and_cancel_require_confirmation(self):
        resp = self.client.get(reverse("asset_detail", args=["TEST"]))
        self.assertContains(resp, "data-trade-form")  # текст окна сделки собирает TradeForm (static/js/cnc/trade.js)
        self.assertContains(resp, 'data-confirm-title="Отменить заявку?"')

    def test_cancel_in_portfolio_requires_confirmation(self):
        resp = self.client.get(reverse("portfolio"))
        self.assertContains(resp, 'data-confirm-title="Отменить заявку?"')


class DateFormatTests(SimpleTestCase):
    def test_date_format_depends_on_language(self):
        from datetime import datetime, timezone as tz

        from django.template import Context, Template

        value = datetime(2026, 11, 29, 13, 43, tzinfo=tz.utc)  # 16:43 по Минску
        tpl = Template("{% dt value %}")
        self.assertEqual(tpl.render(Context({"value": value, "lang": "ru"})), "29.11.2026 16:43")
        self.assertEqual(tpl.render(Context({"value": value, "lang": "en"})), "Nov 29, 2026 16:43")
