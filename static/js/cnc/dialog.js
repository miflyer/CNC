/**
 * Окно подтверждения необратимых действий (выход, сделка, отмена заявки).
 *
 * Работает поверх встроенного в браузер элемента <dialog>
 * (разметка — templates/includes/confirm_modal.html). Кнопки окна лежат
 * в <form method="dialog">: нажатие любой из них закрывает окно, а её
 * value ("ok" или "cancel") попадает в dialog.returnValue.
 */
export class ConfirmDialog {
    #dialog;
    #title;
    #text;
    #okButton;
    #defaultOk;

    constructor(dialog) {
        this.#dialog = dialog;
        this.#title = dialog.querySelector(".modal-title");
        this.#text = dialog.querySelector(".modal-text");
        this.#okButton = dialog.querySelector("[data-confirm-ok]");
        this.#defaultOk = this.#okButton.textContent;
        // клик по затемнённому фону вокруг окна — то же, что «Отмена»
        dialog.addEventListener("click", (event) => {
            if (event.target === dialog) dialog.close("cancel");
        });
    }

    /**
     * Показать окно и дождаться ответа.
     * Возвращает Promise: true — пользователь подтвердил, false — отменил.
     * Использование: if (await dialog.ask({ title: "Выйти?" })) { ... }
     */
    ask({ title, text = "", ok, variant = "dark" }) {
        this.#title.textContent = title;
        this.#text.textContent = text;
        this.#okButton.textContent = ok || this.#defaultOk;
        this.#dialog.dataset.variant = variant; // цвет кнопки: dark, danger, buy, sell
        this.#dialog.returnValue = "";
        this.#dialog.showModal();
        return new Promise((resolve) => {
            this.#dialog.addEventListener("close", () => resolve(this.#dialog.returnValue === "ok"), { once: true });
        });
    }
}
