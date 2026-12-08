"""Двуязычный интерфейс (RU / EN).

Исходный язык — русский: в шаблонах пишем {% t "Рынок" %}, в Python — t("Рынок").
Для английского ищем перевод в словаре EN ниже; если перевода нет —
показываем русский текст (тест core.tests проверяет, что все строки
из шаблонов переведены).

Почему не gettext (.po/.mo)? Для курсовой словарь нагляднее: не нужна
утилита compilemessages, перевод виден прямо в коде. Язык при этом
переключается стандартными средствами Django (set_language + cookie).
"""

from django.utils import translation

SUPPORTED_LANGS = ("ru", "en")
DEFAULT_LANG = "ru"


def get_lang():
    """Текущий язык запроса: 'ru' или 'en'."""
    lang = (translation.get_language() or DEFAULT_LANG)[:2]
    return lang if lang in SUPPORTED_LANGS else DEFAULT_LANG


def t(text, lang=None):
    """Перевод строки на текущий (или указанный) язык."""
    lang = lang or get_lang()
    if lang == "en":
        return EN.get(text, text)
    return text


EN = {
    # --- Каркас и навигация ---
    "Симулятор биржи": "Exchange simulator",
    "Навигация": "Navigation",
    "Хлебные крошки": "Breadcrumbs",
    "Рынок": "Market",
    "Портфель": "Portfolio",
    "История": "History",
    "Рейтинг": "Leaderboard",
    "Баланс": "Balance",
    "Свободные средства": "Available cash",
    "Войти": "Log in",
    "Выйти": "Log out",
    "Регистрация": "Sign up",
    "Язык интерфейса": "Interface language",
    "Сменить тему": "Toggle theme",
    "На рынок": "Back to market",

    # --- Рынок ---
    "Криптовалюты и валютные пары по реальным котировкам": "Cryptocurrencies and currency pairs at real prices",
    "Активов в торговле": "Tradable assets",
    "крипта и валюты": "crypto and forex",
    "Растут за 24 ч": "Up in 24h",
    "Падают за 24 ч": "Down in 24h",
    "из": "of",
    "Курс НБРБ": "NBRB rate",
    "за 1 доллар США": "per 1 US dollar",
    "запасной курс": "fallback rate",
    "Последнее обновление": "Last update",
    "Котировки": "Quotes",
    "Фильтр активов": "Asset filter",
    "Все": "All",
    "Крипта": "Crypto",
    "Валюты": "Forex",
    "Актив": "Asset",
    "Цена": "Price",
    "24 ч": "24h",
    "за 24 ч": "in 24h",
    "Динамика": "Trend",
    "Подсказка": "Hint",
    "Цен пока нет. Запустите": "No prices yet. Run",
    "и обновите страницу.": "and refresh the page.",

    # --- Активы и типы (значения из базы) ---
    "Криптовалюта": "Cryptocurrency",
    "Валюта": "Currency",
    "Евро / Доллар": "Euro / US Dollar",
    "Фунт / Доллар": "Pound / US Dollar",

    # --- Страница актива и график ---
    "Свечи": "Candles",
    "Интервал": "Interval",
    "1 час": "1 hour",
    "1 день": "1 day",
    "Торговля": "Trade",
    "Рыночная": "Market",
    "Лимитная": "Limit",
    "Количество": "Quantity",
    "Цена лимита": "Limit price",
    "Сумма сделки": "Order total",
    "Доступно": "Available",
    "В портфеле": "In portfolio",
    "Средняя цена входа": "Average entry price",
    "Купить": "Buy",
    "Продать": "Sell",
    "Открытые заявки": "Open orders",
    "Тип": "Type",
    "Сумма": "Total",
    "Отменить": "Cancel",

    # --- Подсказка (сигнал) ---
    "Покупать": "Buy",
    "Продавать": "Sell",
    "Держать": "Hold",
    "Текущая цена": "Current price",
    "Средняя за": "Average of last",
    "свечей": "candles",
    "Отклонение от средней": "Deviation from average",
    "Порог сигнала": "Signal threshold",

    # --- Портфель, история, рейтинг ---
    "Стартовый капитал": "Starting balance",
    "История сделок": "Trade history",
    "Общая стоимость": "Total value",
    "деньги + активы": "cash + assets",
    "Прибыль / убыток": "Profit / loss",
    "от старта": "since start",
    "доступно для покупок": "available to spend",
    "В активах": "In assets",
    "по текущим ценам": "at current prices",
    "Структура портфеля": "Portfolio allocation",
    "Деньги": "Cash",
    "Позиции": "Positions",
    "Средняя цена": "Avg. price",
    "Стоимость": "Value",
    "Прибыль": "Profit",
    "Все исполненные покупки и продажи": "All executed buys and sells",
    "Время": "Time",
    "Сторона": "Side",
    "Сделок пока не было.": "No trades yet.",
    "Новее": "Newer",
    "Старее": "Older",
    "Страница": "Page",
    "Рейтинг игроков": "Leaderboard",
    "Игрок": "Player",
    "Капитал": "Equity",
    "это вы": "you",
    "Игроков пока нет.": "No players yet.",

    # --- Заявки (значения choices из trading/models.py) ---
    "Покупка": "Buy",
    "Продажа": "Sell",
    "Ожидает": "Pending",
    "Исполнена": "Executed",
    "Отменена": "Cancelled",

    # --- Сообщения торговли (trading/views.py и trading/services.py) ---
    "Сделка исполнена по рыночной цене": "Order filled at market price",
    "Лимитная заявка размещена": "Limit order placed",
    "Проверьте данные заявки": "Please check the order details",
    "Заявка отменена, средства возвращены": "Order cancelled, funds returned",
    "Количество должно быть больше нуля": "Quantity must be greater than zero",
    "Нет актуальной цены по этому активу": "No current price for this asset",
    "Недостаточно средств: нужно %(need)s, на балансе %(have)s": "Insufficient funds: need %(need)s, available %(have)s",
    "Нет позиции по этому активу": "You have no position in this asset",
    "Недостаточно актива: есть %(have_qty)s, нужно %(need_qty)s": "Not enough of the asset: have %(have_qty)s, need %(need_qty)s",
    "Цена заявки должна быть больше нуля": "Order price must be greater than zero",
    "Недостаточно средств для резерва: нужно %(need)s": "Insufficient funds to reserve: need %(need)s",
    "Заявку уже нельзя отменить": "This order can no longer be cancelled",
    "Минимальная сумма сделки — %(min)s": "Minimum order total is %(min)s",
    "Для лимитной заявки укажите цену": "Enter a price for the limit order",

    # --- Вход и регистрация ---
    "Вход": "Log in",
    "Имя пользователя": "Username",
    "Пароль": "Password",
    "Нет аккаунта?": "No account?",
    "Зарегистрироваться": "Sign up",
    "Повторите пароль": "Repeat password",
    "Уже есть аккаунт?": "Already have an account?",
    "Надёжность": "Strength",
    "слабый": "weak",
    "средний": "fair",
    "хороший": "good",
    "надёжный": "strong",
    "Не меньше 8 символов": "At least 8 characters",
    "Строчная буква": "Lowercase letter",
    "Заглавная буква": "Uppercase letter",
    "Цифра": "Digit",

    # --- Окно подтверждения необратимых действий ---
    "Отмена": "Cancel",
    "Подтвердить": "Confirm",
    "Выйти из аккаунта?": "Log out of your account?",
    "Чтобы снова торговать, нужно будет войти заново.": "You will need to log in again to keep trading.",
    "Отменить заявку?": "Cancel this order?",
    "Зарезервированные деньги или актив вернутся на счёт. Восстановить заявку будет нельзя.":
        "The reserved cash or asset will be returned to your account. The order cannot be restored.",
    "Отменить заявку": "Cancel order",
    "Купить {qty} {symbol}?": "Buy {qty} {symbol}?",
    "Продать {qty} {symbol}?": "Sell {qty} {symbol}?",
    "Сделка пройдёт сразу по текущей рыночной цене, сумма ≈ {total}. Отменить её будет нельзя.":
        "The trade will be executed immediately at the current market price, total ≈ {total}. It cannot be undone.",
    "Лимитная заявка по цене {price}, сумма {total}. Деньги или актив зарезервируются до исполнения или отмены.":
        "Limit order at {price}, total {total}. The cash or asset will be reserved until the order fills or is cancelled.",

    # --- Тексты после упрощения интерфейса ---
    "Обновлено": "Updated",
    "Мало данных для анализа, нужно хотя бы 5 свечей.": "Not enough data to analyse, at least 5 candles are needed.",
    "Цена сильно упала ниже средней. После такого падения часто бывает отскок, поэтому график скорее пойдёт вверх.":
        "The price has dropped well below its average. Such drops are often followed by a rebound, so the chart will probably go up.",
    "Цена сильно выросла выше средней. После такого роста часто бывает откат, поэтому график скорее пойдёт вниз.":
        "The price has risen well above its average. Such rises are often followed by a pullback, so the chart will probably go down.",
    "Цена близко к средней. Короткий тренд вверх.": "The price is close to its average. Short-term trend is up.",
    "Цена близко к средней. Короткий тренд вниз.": "The price is close to its average. Short-term trend is down.",
    "Цена близко к средней, явного движения нет.": "The price is close to its average, no clear movement.",
    "Это простой расчёт по средней цене, а не инвестиционный совет.": "This is a simple calculation based on the average price, not investment advice.",
    "Покупка исполнится, когда цена опустится до лимита, продажа, когда поднимется до него.":
        "A buy fills when the price drops to the limit, a sell when it rises to it.",
    "Чтобы торговать, войдите или зарегистрируйтесь.": "Log in or sign up to trade.",
    "Позиций пока нет.": "No positions yet.",
    "Перейти на рынок": "Go to market",
    "Игроки по размеру капитала": "Players ranked by equity",
    "Введите логин и пароль.": "Enter your username and password.",
    "виртуальные деньги": "virtual money",
    "Спецсимвол (!@#$% и т. п.)": "Special character (!@#$% etc.)",
    "криптовалюта": "cryptocurrency",
    "валюта": "currency",

    "Скачать": "Download",
    "В заявках": "In orders",
    "в заявках": "in orders",
    "ещё в заявках": "plus in orders",
    "из них в заявках": "of which in orders",
    "Двоичный формат (pickle)": "Binary format (pickle)",

    # --- Проверка пароля (core/validators.py, accounts/forms.py) ---
    "Пароли в полях должны быть идентичны": "Passwords do not match",
    "Пароль должен содержать: %(items)s.": "Password must contain: %(items)s.",
    "Пароль должен содержать строчную и заглавную буквы, цифру и спецсимвол.":
        "Password must contain a lowercase and an uppercase letter, a digit and a special character.",
    "строчную букву": "a lowercase letter",
    "заглавную букву": "an uppercase letter",
    "цифру": "a digit",
    "спецсимвол (!@#$% и т. п.)": "a special character (!@#$% etc.)",
}
