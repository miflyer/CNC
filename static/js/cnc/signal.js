import { Poller } from "./poller.js";

/**
 * Карточка подсказки «покупать / продавать / держать» на странице актива.
 * Раз в 15 секунд запрашивает у сервера свежую подсказку и заменяет карточку.
 *
 * Сервер присылает уже готовый HTML (тот же шаблон market/_signal.html),
 * поэтому тексты и переводы не нужно дублировать в JavaScript.
 */
export class SignalCard extends Poller {
    constructor(element, app, intervalMs = 15000) {
        super(intervalMs);
        this.el = element;
        this.app = app;
    }

    async tick() {
        const data = await this.app.api.signal(this.el.dataset.signalUrl);
        // <template> разбирает строку HTML в настоящие элементы, не вставляя их на страницу
        const template = document.createElement("template");
        template.innerHTML = data.html.trim();
        const card = template.content.firstElementChild;
        this.el.replaceWith(card);
        this.el = card; // дальше работаем уже с новой карточкой
    }
}
