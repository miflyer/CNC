import { Component } from "./component.js";

/**
 * Форма, которая перед отправкой спрашивает подтверждение.
 * Подключается к любой форме с атрибутом data-confirm-title
 * (выход из аккаунта, отмена заявки).
 *
 * Как это работает:
 *   1. Пользователь нажал кнопку — браузер начинает отправлять форму (событие submit).
 *   2. Мы отменяем отправку (preventDefault) и показываем окно.
 *   3. Если нажали «Подтвердить» — отправляем форму ещё раз, уже без вопроса.
 *
 * Без JavaScript формы просто отправляются как обычно.
 */
export class ConfirmableForm extends Component {
    #confirmed = false;

    constructor(element, app) {
        super(element, app);
        element.addEventListener("submit", (event) => this.onSubmit(event));
    }

    /**
     * Что написать в окне. Берём из data-атрибутов формы.
     * Наследник может переопределить этот метод (так делает TradeForm) — полиморфизм.
     */
    confirmation(submitter) {
        const data = this.el.dataset;
        return { title: data.confirmTitle, text: data.confirmText, ok: data.confirmOk, variant: data.confirmVariant };
    }

    async onSubmit(event) {
        if (this.#confirmed || !this.app.dialog) {
            this.#confirmed = false; // уже подтвердили — пусть форма уходит на сервер
            return;
        }
        event.preventDefault();
        // event.submitter — нажатая кнопка. Важно для формы сделки: у «Купить» value="buy", у «Продать» — "sell".
        const submitter = event.submitter;
        if (await this.app.dialog.ask(this.confirmation(submitter))) {
            this.#confirmed = true;
            // requestSubmit(кнопка) отправляет форму так, будто нажали именно эту кнопку
            this.el.requestSubmit(submitter);
        }
    }
}
