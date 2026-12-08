/**
 * Базовый класс «делать что-то каждые N миллисекунд» — паттерн «Шаблонный метод».
 *
 * Poller сам управляет таймером и ловит ошибки (start, stop),
 * а ЧТО делать на каждом шаге, решает наследник в методе tick().
 * Так устроены PriceTicker (опрос цен) и SignalCard (обновление подсказки).
 */
export class Poller {
    #timer = null;

    constructor(intervalMs) {
        this.intervalMs = intervalMs;
    }

    /** Запустить опрос. Возвращает сам объект, чтобы можно было писать new X().start(). */
    start() {
        if (this.#timer === null) {
            this.#timer = setInterval(() => this.#safeTick(), this.intervalMs);
        }
        return this;
    }

    /** Остановить опрос. */
    stop() {
        clearInterval(this.#timer);
        this.#timer = null;
    }

    /** Один шаг с перехватом ошибок: сервер недоступен — просто ждём следующего раза. */
    async #safeTick() {
        try {
            await this.tick();
        } catch (error) {
            console.warn(`${this.constructor.name}: ${error.message}`);
        }
    }

    /** Шаг опроса. «Абстрактный» метод: каждый наследник обязан его переопределить. */
    async tick() {
        throw new Error(`${this.constructor.name} должен реализовать метод tick()`);
    }
}
