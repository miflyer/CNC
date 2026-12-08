/**
 * Точка входа клиентской части CNC Exchange.
 *
 * Класс App создаёт общие объекты (шину событий, форматирование, API,
 * окно подтверждения) и подключает компоненты к элементам страницы.
 * Каждый компонент ищет свои элементы сам; если на странице их нет —
 * просто ничего не создаётся.
 *
 * Файл подключается как модуль: <script type="module" src="main.js">.
 * Модули выполняются после загрузки всей разметки, поэтому элементы уже есть.
 */
import { ApiClient } from "./cnc/api.js";
import { CandleChart } from "./cnc/chart.js";
import { ConfirmableForm } from "./cnc/confirm.js";
import { ConfirmDialog } from "./cnc/dialog.js";
import { EventBus } from "./cnc/events.js";
import { Formatter } from "./cnc/format.js";
import { AssetFilter, ClickableRow } from "./cnc/market.js";
import { PasswordMeter } from "./cnc/password.js";
import { LiveChange, LivePrice, PriceTicker } from "./cnc/prices.js";
import { SignalCard } from "./cnc/signal.js";
import { ThemeSwitcher } from "./cnc/theme.js";
import { TradeForm } from "./cnc/trade.js";

class App {
    /** config — window.APP из шаблона: язык, валюта и адреса API. */
    constructor(config) {
        this.bus = new EventBus();
        this.fmt = new Formatter(config);
        this.api = new ApiClient(config.urls);
        const dialog = document.getElementById("confirm-modal");
        this.dialog = dialog ? new ConfirmDialog(dialog) : null;
    }

    start() {
        ThemeSwitcher.mountAll("[data-theme-toggle]", this);
        ClickableRow.mountAll("tr[data-href]", this);
        AssetFilter.mountAll("[data-asset-filter]", this);
        LivePrice.mountAll("[data-live-price]", this);
        LiveChange.mountAll("[data-live-change]", this);
        ConfirmableForm.mountAll("form[data-confirm-title]", this);
        TradeForm.mountAll("[data-trade-form]", this);
        PasswordMeter.mountAll("[data-password-strength]", this);
        if (window.LightweightCharts) {
            CandleChart.mountAll("#chart", this);
        }

        // фоновые опросы сервера — только если на странице есть что обновлять
        if (document.querySelector("[data-live-price]")) {
            new PriceTicker(this).start();
        }
        document.querySelectorAll("[data-signal-url]").forEach((card) => new SignalCard(card, this).start());
    }
}

new App(window.APP).start();
