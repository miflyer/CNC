import { Component } from "./component.js";

/**
 * Индикатор надёжности пароля на странице регистрации.
 *
 * Правила те же, что на сервере (core/validators.py). Окончательно
 * пароль проверяет сервер, а здесь — подсказка прямо во время ввода.
 */
export class PasswordMeter extends Component {
    /**
     * Правило → функция-проверка с регулярным выражением.
     * Флаг /u включает Unicode: \p{L} — любая буква любого алфавита, \p{N} — любая цифра.
     * «Спецсимвол» — всё, что не буква, не цифра и не пробел, плюс «_»
     * (как [^\w\s]|_ в Python).
     */
    static RULES = {
        length: (value) => value.length >= 8,
        lower: (value) => /[a-zа-яё]/.test(value),
        upper: (value) => /[A-ZА-ЯЁ]/.test(value),
        digit: (value) => /\d/.test(value),
        special: (value) => /[^\p{L}\p{N}_\s]|_/u.test(value),
    };

    constructor(element, app) {
        super(element, app);
        this.box = document.querySelector(".strength");
        this.label = this.box.querySelector("[data-strength-text]");
        this.labels = JSON.parse(this.box.dataset.labels); // ["слабый", "средний", "хороший", "надёжный"]
        element.addEventListener("input", () => this.render());
    }

    /** Какие правила выполнены: { length: true, lower: false, ... } */
    static check(password) {
        return Object.fromEntries(Object.entries(this.RULES).map(([name, test]) => [name, test(password)]));
    }

    /** Оценка 0–4 для шкалы из 4 делений: 5 правил → 1 правило = «слабый», все 5 = «надёжный». */
    static score(password) {
        if (!password) return 0;
        const passed = Object.values(this.check(password)).filter(Boolean).length;
        return Math.max(1, passed - 1);
    }

    render() {
        const password = this.el.value;
        const results = PasswordMeter.check(password);
        for (const [name, ok] of Object.entries(results)) {
            document.querySelector(`[data-rule="${name}"]`)?.classList.toggle("ok", ok);
        }
        const score = PasswordMeter.score(password);
        this.box.dataset.score = score; // CSS закрашивает нужное число делений
        this.label.textContent = score ? this.labels[score - 1] : "—";
    }
}
