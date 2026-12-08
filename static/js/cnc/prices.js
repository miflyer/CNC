import { Component } from "./component.js";
import { Poller } from "./poller.js";

/**
 * Опрос цен: раз в 10 секунд забирает /prices/ и публикует событие
 * «prices:update». Сам ничего на странице не меняет — этим занимаются
 * подписчики (LivePrice, LiveChange, TradeForm).
 */
export class PriceTicker extends Poller {
    constructor(app, intervalMs = 10000) {
        super(intervalMs);
        this.app = app;
    }

    /** Шаг опроса — реализация «абстрактного» метода базового класса Poller. */
    async tick() {
        const prices = await this.app.api.prices();
        this.app.bus.emit("prices:update", prices);
    }
}

/**
 * Значение на странице, которое обновляется при новых ценах.
 * Базовый класс: подписывается на событие и находит данные своего актива,
 * а КАК их показать, решает наследник в методе render() — полиморфизм.
 */
class LiveValue extends Component {
    static attribute = ""; // имя data-атрибута, в котором записан символ актива

    constructor(element, app) {
        super(element, app);
        this.symbol = element.getAttribute(this.constructor.attribute);
        app.bus.on("prices:update", (prices) => {
            const item = prices[this.symbol];
            if (item) this.render(item);
        });
    }

    render(item) {
        throw new Error(`${this.constructor.name} должен реализовать render()`);
    }
}

/** Цена актива: <b data-live-price="BTC">. */
export class LivePrice extends LiveValue {
    static attribute = "data-live-price";

    render(item) {
        this.el.textContent = this.app.fmt.price(parseFloat(item.price));
    }
}

/** Изменение за 24 часа: зелёный или красный бейдж <span data-live-change="BTC">. */
export class LiveChange extends LiveValue {
    static attribute = "data-live-change";

    render(item) {
        const change = parseFloat(item.change);
        this.el.textContent = this.app.fmt.percent(change);
        this.el.classList.toggle("badge-up", change >= 0);
        this.el.classList.toggle("badge-down", change < 0);
    }
}
