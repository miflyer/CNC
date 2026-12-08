/**
 * Форматирование чисел, денег и процентов под язык интерфейса.
 * Повторяет серверный core/currency.py, чтобы живые цены выглядели
 * так же, как отрисованные сервером.
 *
 * Все суммы приходят в долларах; для русского интерфейса они
 * пересчитываются в белорусские рубли по курсу (currency.rate).
 */
const NBSP = " "; // неразрывный пробел: «1 234,56 Br» не разорвётся на две строки

export class Formatter {
    // Приватные поля (#) — инкапсуляция: снаружи класса к ним не обратиться.
    #locale;
    #currency;

    /** config — объект window.APP из шаблона: { lang, currency: { code, symbol, rate } } */
    constructor({ lang, currency }) {
        this.lang = lang;
        this.#currency = currency;
        this.#locale = lang === "ru" ? "ru-RU" : "en-US";
    }

    /** Курс: сколько единиц валюты интерфейса в 1 $ (для USD — 1). */
    get rate() {
        return this.#currency.rate;
    }

    /** Доллары → валюта интерфейса. */
    toDisplay(usd) {
        return usd * this.rate;
    }

    /** Валюта интерфейса → доллары (цену лимита пользователь вводит в BYN или $). */
    toUsd(amount) {
        return amount / this.rate;
    }

    /** Сколько знаков после запятой у цены: дорогим активам хватит 2, дешёвым нужно больше. */
    static priceDecimals(value) {
        const abs = Math.abs(value);
        if (abs >= 100) return 2;
        if (abs >= 1) return 4;
        return 6;
    }

    /** Число без знака с разделителями: 1 234,56 (ru) или 1,234.56 (en). */
    number(value, decimals) {
        return new Intl.NumberFormat(this.#locale, {
            minimumFractionDigits: decimals,
            maximumFractionDigits: decimals,
        }).format(Math.abs(value));
    }

    /** Сумма в $ → «$1,234.56» или «3 703,70 Br». */
    money(usd, decimals = 2) {
        const value = this.toDisplay(usd);
        const sign = value < 0 ? "-" : "";
        const num = this.number(value, decimals);
        return this.#currency.code === "USD" ? `${sign}$${num}` : `${sign}${num}${NBSP}${this.#currency.symbol}`;
    }

    /** Цена актива: как деньги, но с подходящим числом знаков. */
    price(usd) {
        return this.money(usd, Formatter.priceDecimals(this.toDisplay(usd)));
    }

    /** Процент со знаком: «+2,50 %» (ru) или «+2.50%» (en). */
    percent(value) {
        const sign = value > 0 ? "+" : value < 0 ? "-" : "";
        const text = sign + this.number(value, 2);
        return this.lang === "ru" ? `${text}${NBSP}%` : `${text}%`;
    }

    /** Количество актива: до 8 знаков, без лишних нулей. */
    quantity(value) {
        return new Intl.NumberFormat(this.#locale, { maximumFractionDigits: 8 }).format(value);
    }
}
