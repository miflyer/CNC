import { Component } from "./component.js";
import { Formatter } from "./format.js";

/**
 * График свечей на странице актива. Рисует библиотека TradingView
 * Lightweight Charts (подключена в market/detail.html, объект window.LightweightCharts).
 *
 * Свечи приходят с сервера в $, для русского интерфейса умножаем на курс BYN.
 * Поверх свечей — линия SMA20 (средняя цена за 20 свечей), на ней основана подсказка.
 */
export class CandleChart extends Component {
    #chart;
    #candles;
    #sma;

    constructor(element, app) {
        super(element, app);
        const fmt = app.fmt;
        this.#chart = window.LightweightCharts.createChart(element, {
            ...this.#themeOptions(),
            autoSize: true,
            // подписи на шкале цен — в валюте интерфейса
            localization: { priceFormatter: (price) => fmt.money(fmt.toUsd(price), Formatter.priceDecimals(price)) },
        });
        this.#candles = this.#chart.addCandlestickSeries({ borderVisible: false });
        this.#sma = this.#chart.addLineSeries({
            lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false,
        });

        // кнопки «1 час / 1 день»
        this.intervalButtons = Array.from(document.querySelectorAll("button[data-interval]"));
        this.intervalButtons.forEach((button) => button.addEventListener("click", () => this.select(button)));

        app.bus.on("theme:change", () => this.#paint()); // сменили тему — перекрашиваем
        this.#paint();
        this.load(element.dataset.interval);
    }

    /** Простая скользящая средняя: для каждой свечи — среднее закрытий за последние `period` свечей. */
    static sma(candles, period) {
        const result = [];
        for (let i = period - 1; i < candles.length; i++) {
            let sum = 0;
            for (let j = i - period + 1; j <= i; j++) sum += candles[j].close;
            result.push({ time: candles[i].time, value: sum / period });
        }
        return result;
    }

    select(button) {
        this.intervalButtons.forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
        this.load(button.dataset.interval);
    }

    async load(interval) {
        const { candles } = await this.app.api.candles(this.el.dataset.url, interval);
        const rate = this.app.fmt.rate;
        // библиотека подписывает время в UTC; сдвигаем на часовой пояс браузера (для Минска +3 ч)
        const offset = -new Date().getTimezoneOffset() * 60;
        const data = candles.map((c) => ({
            time: c.time + offset, open: c.open * rate, high: c.high * rate, low: c.low * rate, close: c.close * rate,
        }));
        this.#candles.setData(data);
        this.#sma.setData(CandleChart.sma(data, Number(this.el.dataset.sma)));
        this.#chart.timeScale().fitContent();
    }

    /** Значение CSS-переменной темы, например --up (зелёный). */
    #css(name) {
        return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    }

    #themeOptions() {
        return {
            layout: { background: { type: "solid", color: "transparent" }, textColor: this.#css("--text-3"), fontFamily: "Inter, sans-serif", fontSize: 11 },
            grid: { vertLines: { color: "transparent" }, horzLines: { color: this.#css("--border") } },
            rightPriceScale: { borderVisible: false },
            timeScale: { borderVisible: false, timeVisible: true },
            crosshair: { mode: 0 },
        };
    }

    #paint() {
        this.#chart.applyOptions(this.#themeOptions());
        const up = this.#css("--up");
        const down = this.#css("--down");
        this.#candles.applyOptions({ upColor: up, downColor: down, wickUpColor: up, wickDownColor: down });
        this.#sma.applyOptions({ color: this.#css("--text-3") });
    }
}
