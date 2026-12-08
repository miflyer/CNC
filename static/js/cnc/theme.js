import { Component } from "./component.js";

/**
 * Кнопка смены темы (луна / солнце).
 *
 * Тема — атрибут data-theme у <html>; цвета в style.css берутся из
 * CSS-переменных, которые для [data-theme="dark"] переопределены.
 * Выбор запоминается в localStorage. Начальную тему ставит маленький
 * скрипт в <head> (templates/includes/head.html), ещё до отрисовки страницы.
 */
export class ThemeSwitcher extends Component {
    static STORAGE_KEY = "theme";

    constructor(element, app) {
        super(element, app); // сначала конструктор базового класса Component
        element.addEventListener("click", () => this.toggle());
    }

    /** Текущая тема: "light" или "dark". */
    get current() {
        return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    }

    toggle() {
        const next = this.current === "dark" ? "light" : "dark";
        document.documentElement.dataset.theme = next;
        try {
            localStorage.setItem(ThemeSwitcher.STORAGE_KEY, next);
        } catch {
            // приватный режим браузера: тема просто не запомнится
        }
        this.app.bus.emit("theme:change", next); // график перекрасится, подписавшись на это событие
    }
}
