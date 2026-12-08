/**
 * Базовый класс для всех компонентов страницы.
 *
 * Компонент «оживляет» один элемент разметки: вешает обработчики,
 * обновляет текст. Общие для всех вещи написаны здесь один раз,
 * наследники (ThemeSwitcher, TradeForm, ...) добавляют своё поведение.
 */
export class Component {
    /**
     * @param {HTMLElement} element — элемент, которым управляет компонент
     * @param {App} app — общие объекты: шина событий, форматирование, API, окно подтверждения
     */
    constructor(element, app) {
        this.el = element;
        this.app = app;
    }

    /**
     * Создать компонент для каждого найденного элемента.
     * `this` в статическом методе — это класс, у которого метод вызвали:
     * TradeForm.mountAll(...) создаст объекты TradeForm, ThemeSwitcher.mountAll(...) — ThemeSwitcher.
     */
    static mountAll(selector, app) {
        return Array.from(document.querySelectorAll(selector), (element) => new this(element, app));
    }

    /** Найти один элемент внутри компонента. */
    find(selector) {
        return this.el.querySelector(selector);
    }

    /** Найти все элементы внутри компонента (массивом). */
    findAll(selector) {
        return Array.from(this.el.querySelectorAll(selector));
    }
}
