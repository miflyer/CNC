/**
 * Все запросы клиента к серверу собраны в одном классе.
 * Адреса не зашиты в код: их передаёт шаблон (window.APP.urls)
 * или сам элемент страницы (data-url, data-signal-url).
 */
export class ApiClient {
    constructor(urls) {
        this.urls = urls;
    }

    /** GET-запрос, ответ в JSON. Приватный метод (#) — снаружи класса не виден. */
    async #getJson(url) {
        const response = await fetch(url, { headers: { Accept: "application/json" } });
        if (!response.ok) {
            throw new Error(`HTTP ${response.status} для ${url}`);
        }
        return response.json();
    }

    /** Текущие цены всех активов: { BTC: { price: "59583.78", change: "0.94" }, ... } (в $). */
    prices() {
        return this.#getJson(this.urls.prices);
    }

    /** Свечи для графика: { candles: [{ time, open, high, low, close }, ...] }. */
    candles(url, interval) {
        return this.#getJson(`${url}?interval=${encodeURIComponent(interval)}`);
    }

    /** Свежая подсказка: { action, forecast, html } — html уже готовая карточка. */
    signal(url) {
        return this.#getJson(url);
    }
}
