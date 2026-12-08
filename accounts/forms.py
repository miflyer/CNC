from django import forms
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from core.i18n import t


class RegisterForm(forms.ModelForm):
    """Форма регистрации: логин, пароль и его повтор.

    Пароль проверяется всеми валидаторами из settings.AUTH_PASSWORD_VALIDATORS.
    """

    password = forms.CharField(widget=forms.PasswordInput)
    password_confirm = forms.CharField(widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ("username",)

    def clean(self):
        """Проверка всей формы: совпадение паролей и надёжность пароля."""
        cleaned_data = super().clean()
        password = cleaned_data.get("password")
        if not password:
            return cleaned_data

        if password != cleaned_data.get("password_confirm"):
            self.add_error("password_confirm", t("Пароли в полях должны быть идентичны"))

        # Надёжность: все валидаторы из settings.AUTH_PASSWORD_VALIDATORS —
        # длина >= 8, не из списка популярных, не только цифры, не похож на логин
        # и наш PasswordStrengthValidator (буквы разного регистра, цифра, спецсимвол).
        try:
            validate_password(password, user=User(username=cleaned_data.get("username", "")))
        except ValidationError as exc:
            self.add_error("password", exc)
        return cleaned_data
