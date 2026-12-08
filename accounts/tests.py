from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

STRONG = "Birzha#2026"


class RegisterViewTests(TestCase):
    def register(self, username="newbie", password=STRONG, confirm=None):
        return self.client.post(reverse("register"), {
            "username": username,
            "password": password,
            "password_confirm": password if confirm is None else confirm,
        })

    def test_register_creates_user_wallet_and_logs_in(self):
        resp = self.register()
        self.assertRedirects(resp, reverse("index"))

        user = User.objects.get(username="newbie")
        # кошелёк создан сигналом — ровно один, со стартовым капиталом
        self.assertEqual(user.wallet.balance, Decimal("10000"))
        # и пользователь сразу залогинен
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_register_with_mismatched_passwords_fails(self):
        resp = self.register(confirm="Birzha#2027")
        self.assertEqual(resp.status_code, 200)  # форма показана снова с ошибкой
        self.assertContains(resp, "Пароли в полях должны быть идентичны")
        self.assertEqual(User.objects.count(), 0)

    def test_weak_password_rejected(self):
        resp = self.register(password="secret123")  # нет заглавной и спецсимвола
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Пароль должен содержать")
        self.assertEqual(User.objects.count(), 0)

    def test_short_password_rejected(self):
        resp = self.register(password="Ab#1")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_password_errors_in_english(self):
        self.client.post(reverse("set_language"), {"language": "en", "next": "/"})
        resp = self.register(password="secret123")
        self.assertContains(resp, "Password must contain")

    def test_duplicate_username_rejected(self):
        User.objects.create_user(username="newbie", password=STRONG)
        resp = self.register()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(User.objects.count(), 1)


class LoginTests(TestCase):
    def test_login_and_logout(self):
        User.objects.create_user(username="trader", password=STRONG)
        resp = self.client.post(reverse("login"), {"username": "trader", "password": STRONG})
        self.assertRedirects(resp, reverse("index"))

        resp = self.client.post(reverse("logout"))
        self.assertRedirects(resp, reverse("index"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_wrong_password_shows_form_again(self):
        User.objects.create_user(username="trader", password=STRONG)
        resp = self.client.post(reverse("login"), {"username": "trader", "password": "wrong"})
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)


class AuthLoggingTests(TestCase):
    def test_failed_login_logged_without_password(self):
        with self.assertLogs("accounts.signals", level="WARNING") as logs:
            self.client.post(reverse("login"), {"username": "ghost", "password": "TopSecret#1"})
        self.assertIn("ghost", logs.output[0])
        self.assertNotIn("TopSecret", logs.output[0])  # пароль в журнал не попадает
