/**
 * Шина событий — паттерн «Наблюдатель» (Observer).
 *
 * Компоненты не вызывают друг друга напрямую: один публикует событие
 * (emit), остальные на него подписаны (on). Например, PriceTicker
 * получил новые цены и сообщил «prices:update» — на это реагируют
 * цены в таблице, процент изменения и форма сделки.
 *
 * Наследуемся от встроенного в браузер EventTarget: он уже умеет
 * хранить подписчиков и рассылать им события.
 */
export class EventBus extends EventTarget {
    /** Опубликовать событие с данными. */
    emit(name, detail) {
        this.dispatchEvent(new CustomEvent(name, { detail }));
    }

    /** Подписаться на событие: handler получит данные события. */
    on(name, handler) {
        this.addEventListener(name, (event) => handler(event.detail));
    }
}
