import { Component } from "./component.js";

/** Вкладки «Все / Крипта / Валюты» над таблицей котировок: скрывают лишние строки. */
export class AssetFilter extends Component {
    constructor(element, app) {
        super(element, app);
        this.buttons = this.findAll("[data-filter]");
        this.buttons.forEach((button) => button.addEventListener("click", () => this.select(button)));
    }

    select(button) {
        this.buttons.forEach((b) => b.setAttribute("aria-selected", String(b === button)));
        const type = button.dataset.filter; // all, crypto или forex
        document.querySelectorAll("tr[data-type]").forEach((row) => {
            row.hidden = type !== "all" && row.dataset.type !== type;
        });
    }
}

/** Строка таблицы, по которой можно кликнуть целиком (переход на страницу актива). */
export class ClickableRow extends Component {
    constructor(element, app) {
        super(element, app);
        element.addEventListener("click", (event) => {
            // клик по ссылке или кнопке внутри строки обрабатывают они сами
            if (event.target.closest("a, button, form")) return;
            window.location.href = element.dataset.href;
        });
    }
}
