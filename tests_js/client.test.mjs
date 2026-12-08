/**
 * Unit-тесты клиентских классов. Запуск: node --test tests_js/
 * (встроенный в Node.js 20+ тест-раннер, ничего устанавливать не нужно).
 *
 * Проверяем «чистую» логику — то, что не зависит от страницы:
 * форматирование денег, правила пароля, скользящую среднюю, шину событий, Poller.
 */
import assert from "node:assert/strict";
import { test } from "node:test";

import { CandleChart } from "../static/js/cnc/chart.js";
import { EventBus } from "../static/js/cnc/events.js";
import { Formatter } from "../static/js/cnc/format.js";
import { PasswordMeter } from "../static/js/cnc/password.js";
import { Poller } from "../static/js/cnc/poller.js";

const NBSP = " ";
const usd = new Formatter({ lang: "en", currency: { code: "USD", symbol: "$", rate: 1 } });
const byn = new Formatter({ lang: "ru", currency: { code: "BYN", symbol: "Br", rate: 3 } });

test("Formatter: доллары в английском интерфейсе", () => {
    assert.equal(usd.money(1234.5), "$1,234.50");
    assert.equal(usd.money(-5), "-$5.00");
});

test("Formatter: рубли в русском интерфейсе пересчитываются по курсу", () => {
    // 1000 $ × 3 = 3000 Br; Intl в ru-RU разделяет тысячи неразрывным пробелом
    assert.equal(byn.money(1000).replace(/\s/g, " "), "3 000,00 Br");
    assert.equal(byn.toUsd(300), 100);
});

test("Formatter: знаков после запятой больше у дешёвых активов", () => {
    assert.equal(Formatter.priceDecimals(90000), 2);
    assert.equal(Formatter.priceDecimals(1.08), 4);
    assert.equal(Formatter.priceDecimals(0.35), 6);
});

test("Formatter: процент со знаком", () => {
    assert.equal(usd.percent(2.5), "+2.50%");
    assert.equal(byn.percent(-1), `-1,00${NBSP}%`);
});

test("PasswordMeter: правила совпадают с серверными", () => {
    assert.deepEqual(PasswordMeter.check("abcdefgh"), {
        length: true, lower: true, upper: false, digit: false, special: false,
    });
    assert.equal(PasswordMeter.check("Birzha#2026").special, true);
    assert.equal(PasswordMeter.check("Hello_2026").special, true); // «_» — спецсимвол, как на сервере
    assert.equal(PasswordMeter.check("Біржа2026і").special, false); // «і» — буква, а не спецсимвол
});

test("PasswordMeter: оценка от 0 до 4", () => {
    assert.equal(PasswordMeter.score(""), 0);
    assert.equal(PasswordMeter.score("abc"), 1);
    assert.equal(PasswordMeter.score("Birzha2026"), 3);
    assert.equal(PasswordMeter.score("Birzha#2026"), 4);
});

test("CandleChart.sma: скользящая средняя", () => {
    const candles = [1, 2, 3, 4, 5].map((close, time) => ({ time, close }));
    assert.deepEqual(CandleChart.sma(candles, 3), [
        { time: 2, value: 2 },
        { time: 3, value: 3 },
        { time: 4, value: 4 },
    ]);
    assert.deepEqual(CandleChart.sma(candles.slice(0, 2), 3), []); // свечей меньше периода — линии нет
});

test("EventBus: подписчик получает данные события", () => {
    const bus = new EventBus();
    const received = [];
    bus.on("prices:update", (data) => received.push(data));
    bus.emit("prices:update", { BTC: 1 });
    assert.deepEqual(received, [{ BTC: 1 }]);
});

test("Poller: без переопределённого tick() — ошибка (абстрактный метод)", async () => {
    await assert.rejects(new Poller(1000).tick(), /должен реализовать метод tick/);
});
