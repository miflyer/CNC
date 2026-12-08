import re

from django.core.exceptions import ValidationError

from .i18n import t

# (регулярка, чего не хватает). Буквы — и латиница, и кириллица.
PASSWORD_RULES = [
    (r"[a-zа-яё]", "строчную букву"),
    (r"[A-ZА-ЯЁ]", "заглавную букву"),
    (r"\d", "цифру"),
    (r"[^\w\s]|_", "спецсимвол (!@#$% и т. п.)"),
]


def missing_password_rules(password):
    """Список требований, которым пароль НЕ удовлетворяет (пустой — всё хорошо)."""
    return [label for pattern, label in PASSWORD_RULES if not re.search(pattern, password)]


class PasswordStrengthValidator:
    """Проверка надёжности пароля по набору символов.

    Подключён в settings.AUTH_PASSWORD_VALIDATORS рядом со стандартными
    (минимальная длина 8, не слишком простой, не только цифры).
    Та же проверка дублируется в браузере (static/js/cnc/password.js, класс PasswordMeter) для подсказки
    на лету, но решает всегда сервер.
    """

    def validate(self, password, user=None):
        """Бросает ValidationError со списком недостающих типов символов."""
        missing = missing_password_rules(password)
        if missing:
            raise ValidationError(
                t("Пароль должен содержать: %(items)s.") % {"items": ", ".join(t(m) for m in missing)},
                code="password_too_weak",
            )

    def get_help_text(self):
        """Подсказка о требованиях к паролю (Django показывает её у поля)."""
        return t("Пароль должен содержать строчную и заглавную буквы, цифру и спецсимвол.")
