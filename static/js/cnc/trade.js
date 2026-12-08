import { ConfirmableForm } from "./confirm.js";

/** Подставить значения в шаблон: fill("Купить {qty} {symbol}?", { qty: 1, symbol: "BTC" }). */
function fill(template, values) {
    return template.replace(/\{(\w+)\}/g, (match, key) => values[key] ?? "");
}

/**
 * Форма сделки на странице актива.
 *
 * Наследует ConfirmableForm (окно подтверждения перед отправкой) и добавляет:
 *   - вкладки «Рыночная / Лимитная»;
 *   - пересчёт «Суммы сделки» при вводе и при обновлении цены;
 *   - свой текст окна подтверждения: «Купить 0,5 BTC? …сумма ≈ 9 000 Br».
 */
export class TradeForm extends ConfirmableForm {
    constructor(element, app) {
        super(element, app);
        this.symbol = element.dataset.symbol;
        this.priceUsd = parseFloat(element.dataset.priceUsd); // текущая цена актива в $
        this.qtyInput = this.find("[data-qty]");
        this.limitInput = this.find("[data-limit-price]");
        this.limitField = this.find("[data-limit-only]");
        this.typeInput = this.find("[data-order-type]");
        this.totalEl = this.find("[data-total]");

        // вкладки стоят над формой, поэтому ищем их во всём документе
        this.tabs = Array.from(document.querySelectorAll("[data-order-tab]"));
        this.tabs.forEach((tab) => tab.addEventListener("click", () => this.setType(tab.dataset.orderTab)));
        element.addEventListener("input", () => this.renderTotal());

        // пришли новые цены — обновляем цену своего актива и сумму сделки
        app.bus.on("prices:update", (prices) => {
            const item = prices[this.symbol];
            if (!item) return;
            this.priceUsd = parseFloat(item.price);
            this.renderTotal();
        });
    }

    get isLimit() {
        return this.typeInput.value === "limit";
    }

    get quantity() {
        return parseFloat(this.qtyInput.value);
    }

    /** Переключить тип заявки: "market" или "limit". */
    setType(type) {
        const isLimit = type === "limit";
        this.tabs.forEach((tab) => tab.setAttribute("aria-selected", String(tab.dataset.orderTab === type)));
        this.typeInput.value = type;
        this.limitField.hidden = !isLimit;
        this.limitInput.disabled = !isLimit; // выключенное поле не отправляется на сервер
        this.limitInput.required = isLimit;
        if (isLimit && !this.limitInput.value) {
            // подсказываем текущую цену в валюте интерфейса
            const price = this.app.fmt.toDisplay(this.priceUsd);
            this.limitInput.value = price.toFixed(this.app.fmt.constructor.priceDecimals(price));
        }
        this.renderTotal();
    }

    /** Сумма сделки в $ или null, если данных не хватает. */
    totalUsd() {
        const qty = this.quantity;
        if (!(qty > 0)) return null;
        if (this.isLimit) {
            const limit = parseFloat(this.limitInput.value); // в валюте интерфейса
            return limit > 0 ? qty * this.app.fmt.toUsd(limit) : null;
        }
        return qty * this.priceUsd;
    }

    renderTotal() {
        const usd = this.totalUsd();
        this.totalEl.textContent = usd === null ? "—" : `≈ ${this.app.fmt.money(usd)}`;
    }

    /** Переопределяем метод ConfirmableForm: текст окна зависит от кнопки и введённых чисел. */
    confirmation(submitter) {
        const side = submitter?.value === "sell" ? "sell" : "buy";
        const data = this.el.dataset;
        const fmt = this.app.fmt;
        const values = {
            qty: fmt.quantity(this.quantity),
            symbol: this.symbol,
            total: fmt.money(this.totalUsd() ?? 0),
        };
        if (this.isLimit) {
            values.price = fmt.price(fmt.toUsd(parseFloat(this.limitInput.value)));
        }
        return {
            title: fill(side === "buy" ? data.msgBuyTitle : data.msgSellTitle, values),
            text: fill(this.isLimit ? data.msgLimit : data.msgMarket, values),
            ok: side === "buy" ? data.msgBuyOk : data.msgSellOk,
            variant: side, // зелёная кнопка для покупки, красная для продажи
        };
    }
}
