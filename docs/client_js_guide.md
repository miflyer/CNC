# Клиентская часть CNC Exchange: разбор кода

Документ для подготовки к защите. Объясняет, как устроен JavaScript в `static/js/`, какие конструкции языка там используются и где в нём ООП и паттерны. Диаграмма классов: `docs/diagrams/classes_client.png`.

---

## 1. Что такое «клиентская часть» в этом проекте

Сайт работает так:

1. Браузер просит страницу, например `/asset/BTC/`.
2. Django собирает HTML из шаблона (`market/templates/market/detail.html`) и отдаёт его.
3. Браузер показывает HTML, применяет стили `static/css/style.css` и запускает JavaScript `static/js/main.js`.
4. Дальше страница «живёт» сама: раз в 10 секунд спрашивает у сервера новые цены, рисует график, считает сумму сделки, показывает окно подтверждения, меняет тему.

**Клиентская часть = шаблоны (HTML) + стили (CSS) + JavaScript.** Сервер на Django — поставщик данных: отдаёт страницы и JSON (`/prices/`, `/asset/BTC/candles/`, `/asset/BTC/signal/`).

Важная мысль для защиты: **сайт работает и без JavaScript** — формы отправляются, страницы открываются. JavaScript делает его удобнее: живые цены, график, подсказки, подтверждения. Такой подход называется *прогрессивное улучшение*.

---

## 2. Как JavaScript попадает на страницу

В конце `templates/base.html`:

```html
<script type="module" src="/static/js/main.js?v=..."></script>
```

- `type="module"` — файл является **модулем**. Модуль может подключать другие файлы через `import` и отдавать свои классы через `export`. Без этого весь код пришлось бы держать в одном большом файле.
- Модули запускаются **после того, как браузер прочитал всю страницу**, поэтому все элементы уже существуют и их можно искать.
- `?v=...` — номер версии. Меняется при перезапуске сервера, чтобы браузер не взял старый файл из кеша.

Ещё один маленький скрипт стоит прямо в `<head>` (`templates/includes/head.html`). Он:
- ставит тему (светлая/тёмная) **до** отрисовки — иначе страница на долю секунды мигнёт светлой;
- кладёт в `window.APP` язык, валюту, курс и адреса API — так JavaScript узнаёт, что показывать «Br» и умножать на 3,0061.

```js
window.APP = {
    lang: "ru",
    currency: { code: "BYN", symbol: "Br", rate: 3.0061 },
    urls: { prices: "/prices/" }
};
```

---

## 3. Карта файлов

```
static/js/
├── main.js            класс App — запускает всё остальное
└── cnc/
    ├── events.js      EventBus — шина событий
    ├── format.js      Formatter — деньги, проценты, BYN/USD
    ├── api.js         ApiClient — запросы к серверу
    ├── component.js   Component — базовый класс компонентов
    ├── poller.js      Poller — базовый класс «делать раз в N секунд»
    ├── theme.js       ThemeSwitcher — кнопка темы
    ├── market.js      AssetFilter (вкладки Все/Крипта/Валюты), ClickableRow (клик по строке)
    ├── prices.js      PriceTicker (опрос цен), LiveValue → LivePrice, LiveChange
    ├── signal.js      SignalCard — обновление подсказки
    ├── dialog.js      ConfirmDialog — окно «Вы уверены?»
    ├── confirm.js     ConfirmableForm — форма с подтверждением
    ├── trade.js       TradeForm — форма сделки (наследник ConfirmableForm)
    ├── password.js    PasswordMeter — индикатор надёжности пароля
    └── chart.js       CandleChart — график свечей
```

Каждый класс — в своём файле и отвечает за одну вещь. Так проще читать и менять код.

---

## 4. Конструкции JavaScript, которые встречаются в коде

| Конструкция | Пример | Что значит |
|---|---|---|
| `class` | `class Formatter { ... }` | Описание объекта: какие у него данные и действия (методы) |
| `constructor` | `constructor(element, app) { this.el = element; }` | Функция, которая выполняется при создании объекта через `new` |
| `new` | `new Formatter(config)` | Создать объект класса |
| `extends` | `class TradeForm extends ConfirmableForm` | Наследование: TradeForm получает всё, что умеет ConfirmableForm, и добавляет своё |
| `super(...)` | `super(element, app)` | Вызвать конструктор родителя. В наследнике обязателен до использования `this` |
| `static` | `static mountAll(...)`, `static RULES = {...}` | Принадлежит классу, а не объекту: `PasswordMeter.RULES`, `TradeForm.mountAll(...)` |
| `#поле` | `#currency`, `#getJson()` | Приватное поле или метод: доступно только внутри класса. Это **инкапсуляция** |
| `get` | `get rate() { ... }` | Геттер: читается как свойство (`fmt.rate`), но внутри — функция |
| `import` / `export` | `import { Component } from "./component.js"` | Подключить класс из другого файла / разрешить его подключать |
| `async` / `await` | `const prices = await this.app.api.prices();` | Ждать ответа сервера, не «замораживая» страницу |
| `Promise` | `return new Promise((resolve) => ...)` | «Обещание» результата в будущем. `await` ждёт, пока оно выполнится |
| `=>` | `(price) => fmt.money(price)` | Короткая запись функции (стрелочная функция) |
| `` `...${x}...` `` | `` `HTTP ${response.status}` `` | Строка с подстановкой значений |
| `?.` | `submitter?.value` | Если `submitter` пустой — вернуть `undefined`, а не упасть с ошибкой |
| `??` | `values[key] ?? ""` | Если слева `null`/`undefined` — взять значение справа |
| `{ lang, currency }` | `constructor({ lang, currency })` | Деструктуризация: достать поля из объекта сразу в переменные |
| `...` | `{ ...this.#themeOptions(), autoSize: true }` | Скопировать все поля объекта и добавить свои |
| `data-*` | `<b data-live-price="BTC">` → `el.dataset.livePrice` | Свои атрибуты в HTML, через них шаблон передаёт данные в JS |

---

## 5. Файлы по порядку

### 5.1 `main.js` — класс App

Точка входа. Создаёт общие объекты и раздаёт их компонентам:

```js
class App {
    constructor(config) {
        this.bus = new EventBus();          // шина событий
        this.fmt = new Formatter(config);   // форматирование денег
        this.api = new ApiClient(config.urls);  // запросы к серверу
        this.dialog = ...new ConfirmDialog(...);  // окно подтверждения
    }

    start() {
        ThemeSwitcher.mountAll("[data-theme-toggle]", this);
        TradeForm.mountAll("[data-trade-form]", this);
        ...
        new PriceTicker(this).start();
    }
}
new App(window.APP).start();
```

`mountAll(селектор, app)` находит на странице все подходящие элементы и для каждого создаёт объект. Если элемента нет (например, графика нет на главной), ничего не создаётся — ошибки не будет.

Компоненты получают `app` и через него пользуются общими объектами: `this.app.fmt.money(...)`, `this.app.bus.emit(...)`. Так не нужно создавать по форматтеру в каждом компоненте.

### 5.2 `events.js` — EventBus (паттерн «Наблюдатель»)

```js
export class EventBus extends EventTarget {
    emit(name, detail) { this.dispatchEvent(new CustomEvent(name, { detail })); }
    on(name, handler)  { this.addEventListener(name, (event) => handler(event.detail)); }
}
```

**Проблема, которую решает.** Когда приходят новые цены, обновиться должны: цена в таблице, процент изменения, сумма в форме сделки. Можно было бы в коде опроса вызывать их все по очереди, но тогда опрос «знает» про всех. Добавил новый блок — правь опрос.

**Решение.** Опрос просто объявляет: «пришли цены» (`emit("prices:update", ...)`). Кому интересно — подписались заранее (`on("prices:update", ...)`). Опрос про подписчиков ничего не знает.

Аналогия: радиостанция вещает, а кто хочет — включает приёмник. Станции не нужен список слушателей.

`EventTarget` — встроенный класс браузера, который уже умеет хранить подписчиков. Мы от него наследуемся и добавляем два удобных метода.

События в проекте:
- `prices:update` — пришли новые цены (публикует PriceTicker, слушают LivePrice, LiveChange, TradeForm);
- `theme:change` — сменилась тема (публикует ThemeSwitcher, слушает CandleChart, чтобы перекрасить график).

### 5.3 `format.js` — Formatter

Превращает число в красивую строку: `1234.5` → `«$1,234.50»` или `«3 711,03 Br»`.

- Внутри хранит язык и валюту в **приватных полях** `#locale` и `#currency`. Снаружи их не изменить — только через методы. Это и есть инкапсуляция.
- `toDisplay(usd)` умножает на курс, `toUsd(amount)` делит на курс. Все суммы приходят с сервера в долларах, а показываются в валюте интерфейса.
- `Intl.NumberFormat` — встроенный в браузер инструмент: знает, что в России тысячи разделяют пробелом и пишут запятую, а в США — наоборот.
- `static priceDecimals(value)`: у биткоина за 179 000 Br копейки не важны (2 знака), у ADA за 0,43 Br важны (6 знаков).

Та же логика есть на сервере в `core/currency.py`: страницу сначала рисует сервер, а потом цены обновляет JavaScript, и выглядеть они должны одинаково.

### 5.4 `api.js` — ApiClient

Все запросы к серверу в одном месте:

```js
async #getJson(url) {
    const response = await fetch(url, ...);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
}
prices() { return this.#getJson(this.urls.prices); }
```

- `fetch` — запрос к серверу из JavaScript без перезагрузки страницы.
- `await` — подождать ответ. Пока ждём, страница работает (можно кликать).
- `#getJson` приватный: компоненты вызывают понятные методы `prices()`, `candles()`, `signal()` и не думают о деталях HTTP.
- Адреса не зашиты в код: их передаёт шаблон через `window.APP.urls` и `data-url`. Если поменять адрес в `urls.py`, JS менять не придётся.

### 5.5 `component.js` — базовый класс Component

```js
export class Component {
    constructor(element, app) { this.el = element; this.app = app; }
    static mountAll(selector, app) {
        return Array.from(document.querySelectorAll(selector), (element) => new this(element, app));
    }
    find(selector) { return this.el.querySelector(selector); }
}
```

Общее для всех компонентов: «у меня есть мой элемент (`this.el`) и доступ к общим объектам (`this.app`)».

Хитрое место — `new this(...)` в статическом методе. `this` здесь — класс, у которого вызвали метод. `TradeForm.mountAll(...)` создаст `TradeForm`, `ThemeSwitcher.mountAll(...)` — `ThemeSwitcher`. Метод один, а работает для всех наследников.

### 5.6 `poller.js` — базовый класс Poller (паттерн «Шаблонный метод»)

```js
export class Poller {
    start() { this.#timer = setInterval(() => this.#safeTick(), this.intervalMs); }
    async #safeTick() {
        try { await this.tick(); }
        catch (error) { console.warn(...); }   // сервер не ответил — попробуем в следующий раз
    }
    async tick() { throw new Error("должен реализовать tick()"); }   // «абстрактный» метод
}
```

**Шаблонный метод:** базовый класс задаёт порядок действий (запустить таймер → каждый раз вызвать шаг → поймать ошибку), а сам шаг (`tick`) пишет наследник:
- `PriceTicker.tick()` — запросить цены и объявить событие;
- `SignalCard.tick()` — запросить подсказку и заменить карточку.

В JavaScript нет ключевого слова `abstract`, как в Java. Поэтому «абстрактный» метод — это метод, который бросает ошибку: если наследник забыл его переопределить, ошибка сразу это покажет.

### 5.7 `theme.js` — ThemeSwitcher

По клику меняет атрибут `<html data-theme="dark">`. В `style.css` все цвета — переменные (`--bg`, `--text`, ...), и для `[data-theme="dark"]` у них другие значения. Поэтому смена одного атрибута перекрашивает весь сайт. Выбор сохраняется в `localStorage` — хранилище браузера, которое переживает перезагрузку. В конце объявляется событие `theme:change`, чтобы перекрасился график.

### 5.8 `market.js` — AssetFilter и ClickableRow

- `AssetFilter` — вкладки «Все / Крипта / Валюты». У каждой строки таблицы есть `data-type="crypto"` или `"forex"`; при выборе вкладки лишним строкам ставится `hidden`.
- `ClickableRow` — клик в любом месте строки открывает страницу актива. Если кликнули по ссылке или кнопке внутри строки, ничего не делаем: они обрабатывают клик сами.

### 5.9 `prices.js` — живые цены

```js
export class PriceTicker extends Poller {
    async tick() {
        const prices = await this.app.api.prices();
        this.app.bus.emit("prices:update", prices);
    }
}

class LiveValue extends Component {
    static attribute = "";
    constructor(element, app) {
        super(element, app);
        this.symbol = element.getAttribute(this.constructor.attribute);
        app.bus.on("prices:update", (prices) => {
            const item = prices[this.symbol];
            if (item) this.render(item);   // render у каждого наследника свой — полиморфизм
        });
    }
    render(item) { throw new Error("..."); }
}

export class LivePrice extends LiveValue {
    static attribute = "data-live-price";
    render(item) { this.el.textContent = this.app.fmt.price(parseFloat(item.price)); }
}

export class LiveChange extends LiveValue {
    static attribute = "data-live-change";
    render(item) { /* процент и цвет бейджа */ }
}
```

Это лучший пример **полиморфизма** в клиенте. Базовый `LiveValue` подписывается на цены и вызывает `this.render(item)`, не зная, что именно будет нарисовано. `LivePrice` нарисует цену, `LiveChange` — процент с зелёным или красным цветом. Один и тот же вызов — разное поведение.

### 5.10 `signal.js` — SignalCard

Раз в 15 секунд спрашивает у сервера свежую подсказку. Сервер присылает **готовый HTML** карточки (тот же шаблон `market/_signal.html`, что и при первой отрисовке). Поэтому тексты «Покупать / Продавать / Держать» и переводы не нужно дублировать в JavaScript.

`<template>` используется, чтобы превратить строку HTML в настоящий элемент, а `replaceWith` — чтобы заменить старую карточку новой.

### 5.11 `dialog.js` — ConfirmDialog

Обёртка над встроенным элементом `<dialog>` (разметка в `templates/includes/confirm_modal.html`). Главный метод:

```js
ask({ title, text, ok, variant }) {
    // заполнить заголовок, текст, кнопку
    this.#dialog.showModal();
    return new Promise((resolve) => {
        this.#dialog.addEventListener("close", () => resolve(this.#dialog.returnValue === "ok"), { once: true });
    });
}
```

Использование читается как обычный текст: `if (await dialog.ask({ title: "Выйти?" })) { ... }`.

Как работает: кнопки окна лежат в `<form method="dialog">`. Нажатие любой из них закрывает окно, а `value` кнопки (`"ok"` или `"cancel"`) попадает в `dialog.returnValue`. Promise «ждёт» закрытия окна и отвечает `true` или `false`.

### 5.12 `confirm.js` — ConfirmableForm

Подключается к любой форме с `data-confirm-title` (выход, отмена заявки).

1. Пользователь нажал кнопку — браузер начинает отправку (событие `submit`).
2. `event.preventDefault()` — отменяем отправку и показываем окно.
3. Нажали «Подтвердить» — запоминаем это в `#confirmed` и отправляем форму заново через `requestSubmit(submitter)`. Второй раз окно не показывается.

`event.submitter` — нажатая кнопка. Это важно для формы сделки: у «Купить» `value="buy"`, у «Продать» `value="sell"`. `requestSubmit(submitter)` отправляет форму так, будто нажали именно эту кнопку, и сервер получает правильную сторону сделки.

Метод `confirmation()` возвращает, что написать в окне. Его переопределяет TradeForm.

### 5.13 `trade.js` — TradeForm (наследование + полиморфизм)

`class TradeForm extends ConfirmableForm` — форма сделки **уже умеет** спрашивать подтверждение (это унаследовано), и добавляет своё:
- вкладки «Рыночная / Лимитная» (`setType`) — показывает поле цены лимита и подставляет в него текущую цену;
- пересчёт «Суммы сделки» при вводе (`renderTotal`) и при обновлении цен (подписка на `prices:update`);
- **свой** метод `confirmation()`: текст окна собирается из введённых чисел — «Продать 0,1 ETH? Лимитная заявка по цене 9 000,00 Br, сумма 900,00 Br…».

Когда ConfirmableForm внутри `onSubmit` вызывает `this.confirmation(submitter)`, для формы сделки выполняется версия из TradeForm. Это и есть **полиморфизм через переопределение метода**.

Цену лимита пользователь вводит в валюте интерфейса (Br или $). Для расчёта суммы она переводится в доллары `fmt.toUsd(...)`. На сервере то же самое делает `trading/views.py`.

### 5.14 `password.js` — PasswordMeter (регулярные выражения)

```js
static RULES = {
    length:  (v) => v.length >= 8,
    lower:   (v) => /[a-zа-яё]/.test(v),
    upper:   (v) => /[A-ZА-ЯЁ]/.test(v),
    digit:   (v) => /\d/.test(v),
    special: (v) => /[^\p{L}\p{N}_\s]|_/u.test(v),
};
```

Разбор регулярок:
- `[a-zа-яё]` — один любой символ из диапазонов: латинская строчная или русская строчная (ё — отдельно, она стоит вне диапазона а–я).
- `\d` — цифра.
- `[^\p{L}\p{N}_\s]|_` — «спецсимвол»: `[^...]` значит «любой символ, кроме перечисленных»; `\p{L}` — любая буква любого алфавита, `\p{N}` — любая цифра, `\s` — пробел. То есть «не буква, не цифра, не подчёркивание и не пробел» **или** само подчёркивание. Флаг `u` в конце включает Unicode, без него `\p{...}` не работает.

Те же правила — на сервере в `core/validators.py` (там `[^\w\s]|_`; в Python `\w` — это буквы любых алфавитов, цифры и подчёркивание). Клиент подсказывает во время ввода, а **решает всегда сервер**: JavaScript можно отключить или обойти.

Оценка: 5 правил, шкала из 4 делений. 1–2 выполненных правила — «слабый», 5 — «надёжный».

### 5.15 `chart.js` — CandleChart

График рисует сторонняя библиотека TradingView Lightweight Charts (подключена в `detail.html` с CDN unpkg). Наш класс:
- создаёт график и две «серии»: свечи и линию SMA20;
- `load(interval)` — запрашивает свечи у сервера, умножает цены на курс (для BYN) и отдаёт библиотеке;
- `static sma(data, period)` — считает скользящую среднюю: для каждой свечи — среднее закрытий за последние 20;
- `#paint()` — берёт цвета из CSS-переменных темы. При событии `theme:change` график перекрашивается.

---

## 6. Что происходит, когда…

### …приходят новые цены

```
каждые 10 с: PriceTicker.tick()
   → ApiClient.prices()            GET /prices/  → { "BTC": { "price": "59583.78", "change": "0.94" }, ... }
   → bus.emit("prices:update", ...)
        ├─ LivePrice.render()      цена в таблице: «179 114,80 Br»
        ├─ LiveChange.render()     бейдж: «+0,94 %», зелёный
        └─ TradeForm               обновляет свою цену и «Сумму сделки»
```

### …нажимаю «Купить»

```
1. Браузер проверяет поля (required, min) и начинает отправку → событие submit
2. ConfirmableForm.onSubmit: отменяет отправку
3. this.confirmation(кнопка)   ← вызовется версия TradeForm: «Купить 0,01 BTC? …сумма ≈ 1 791,15 Br»
4. ConfirmDialog.ask(...)      → окно, ждём ответа (await)
5a. «Отмена»      → ничего не происходит
5b. «Подтвердить» → requestSubmit(кнопка «Купить») → POST /trade/ с side=buy
6. Сервер (trading/views.py → trading/services.py) проверяет деньги и проводит сделку,
   возвращает страницу с сообщением «Сделка исполнена по рыночной цене»
```

### …меняю тему

```
ThemeSwitcher.toggle()
   → <html data-theme="dark">   CSS-переменные меняются, весь сайт перекрашивается
   → localStorage["theme"] = "dark"
   → bus.emit("theme:change")   → CandleChart.#paint() перекрашивает график
```

---

## 7. ООП и паттерны в клиенте — шпаргалка

| Принцип / паттерн | Где показать |
|---|---|
| **Абстракция** | `Component`, `Poller`, `LiveValue` описывают общее поведение, не вдаваясь в детали; `Poller.tick()` и `LiveValue.render()` — «абстрактные» методы |
| **Инкапсуляция** | приватные поля и методы `#currency`, `#locale` (Formatter), `#getJson` (ApiClient), `#timer` (Poller), `#confirmed` (ConfirmableForm), `#chart` (CandleChart) |
| **Наследование** | все компоненты `extends Component`; `TradeForm extends ConfirmableForm`; `LivePrice/LiveChange extends LiveValue`; `PriceTicker/SignalCard extends Poller`; `EventBus extends EventTarget` |
| **Полиморфизм** | `LiveValue` вызывает `render()` — у LivePrice и LiveChange он разный; `ConfirmableForm` вызывает `confirmation()` — у TradeForm своя версия; `Poller` вызывает `tick()` |
| **Наблюдатель** | `EventBus`: события `prices:update`, `theme:change` |
| **Шаблонный метод** | `Poller.start()` → `tick()` у наследников |
| **Фасад** | `ApiClient` — простые методы вместо работы с fetch, адресами и ошибками |
| **Единая точка сборки** | `App` в `main.js` создаёт общие объекты и передаёт их компонентам (внедрение зависимостей через конструктор) |

---

## 8. Вопросы, которые могут задать

**Почему классы, а не просто функции?**
Код разбит на самостоятельные части с понятной ответственностью. Общее поведение (`mountAll`, таймер, подписка на цены) написано один раз в базовом классе и наследуется. Новый компонент — новый класс, остальной код не трогаем.

**Что будет, если отключить JavaScript?**
Сайт продолжит работать: страницы рисует сервер, формы отправляются обычным образом. Пропадут живые цены, график, подсказки при вводе и окна подтверждения.

**Почему цены не через WebSocket?**
Котировки на сервере обновляются раз в минуту, поэтому опроса раз в 10 секунд достаточно. Это проще: не нужен отдельный сервер для WebSocket. Для учебного проекта это осознанное упрощение.

**Где хранится выбранная тема? А язык?**
Тема — в `localStorage` браузера (это чисто визуальная настройка). Язык — в cookie, потому что его должен знать сервер: от языка зависят тексты страниц и валюта.

**Зачем проверять пароль и в браузере, и на сервере?**
В браузере — для удобства: подсказка во время ввода. На сервере — для безопасности: проверку в браузере можно обойти, отправив запрос напрямую.

**Что такое `async/await`?**
Запрос к серверу занимает время. `await` говорит: «подожди ответ, а потом продолжай». Пока ждём, страница не зависает.

**Что такое Promise в `ConfirmDialog.ask`?**
Обещание ответа в будущем: окно открыли, а ответ (подтвердил / отменил) будет, когда пользователь нажмёт кнопку. `await dialog.ask(...)` ждёт этого момента.

**Зачем `#` перед именами?**
Это приватные поля и методы — доступны только внутри класса. Так никто снаружи случайно не изменит, например, курс валюты в форматтере.

**Почему `super(element, app)` первой строкой конструктора?**
Наследник сначала должен дать родителю создать «базовую часть» объекта. До вызова `super` в JavaScript нельзя использовать `this`.

**Что значит `new this(element, app)` в `mountAll`?**
В статическом методе `this` — это класс, у которого метод вызвали. Поэтому один метод создаёт объекты нужного наследника.

**Откуда JavaScript знает, что показывать рубли?**
Шаблон кладёт в `window.APP` язык, валюту и курс НБРБ (`templates/includes/head.html`). Formatter умножает доллары на курс.

**Почему сумма в окне подтверждения со знаком «≈»?**
Рыночная сделка проходит по цене в момент обработки на сервере, а она может немного отличаться от показанной. Точная сумма будет в истории сделок.
