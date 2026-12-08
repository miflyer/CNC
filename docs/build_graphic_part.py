"""Сборка графической части курсового проекта (листы А4 с рамкой и основной надписью).

Запуск из корня проекта:
    pip install pymupdf          # только для сборки PDF, в requirements.txt не входит
    dot -Tpng ...                # картинки диаграмм собираются из docs/diagrams/*.dot (см. README)
    python docs/build_graphic_part.py

Результат: docs/graphic_part.pdf. Рамка: поле слева 20 мм, остальные 5 мм.
Основная надпись — форма 2 по ГОСТ 2.104 (185 × 40 мм), как в образце кафедры.
"""

from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "graphic_part.pdf"

MM = 72 / 25.4  # пунктов в миллиметре
A4_W, A4_H = 210 * MM, 297 * MM

FONT_DIR = Path("/System/Library/Fonts/Supplemental")
FONT = FONT_DIR / "Times New Roman.ttf"
FONT_BOLD = FONT_DIR / "Times New Roman Bold.ttf"

# ---- данные основной надписи (поправьте под себя) ----
DOC_CODE = "КП–10701324–2026–{:02d}"  # шифр документа: при необходимости замените номер группы на номер зачётки
TITLE = "Клиентская часть веб-приложения\nдля моделирования поведения\nбиржевой торговой системы"
PEOPLE = [("Разраб.", "Сосновский"), ("Руковод.", "Ошуковская"), ("Консульт.", "Ошуковская"), ("Н.контр.", "")]
ORG = "гр. 10701324\nБНТУ, г. Минск"

# Графическая часть по заданию: интерфейс пользователя и схемы алгоритмов.
# Диаграммы классов, архитектура и информационная модель идут рисунками в записку.
SHEETS = [
    ("Интерфейс пользователя: страница актива (RU, BYN)\nи список котировок (EN, USD)", [
        "screenshots/asset_ru_light.jpg", "screenshots/market_en_light.jpg",
    ]),
    ("Интерфейс пользователя: портфель (тёмная тема)\nи подтверждение сделки", [
        "screenshots/portfolio_ru_dark.jpg", "screenshots/asset_confirm_ru.jpg",
    ]),
    ("Блок-схема алгоритма подсказки «покупать / продавать / держать»", ["diagrams/algo_signal.png"]),
    ("Блок-схема алгоритма получения котировок\nс переключением источников", ["diagrams/algo_sources.png"]),
    ("Блок-схема алгоритма исполнения рыночной заявки", ["diagrams/algo_market_order.png"]),
]


def text(page, rect, value, size=10, bold=False, align=pymupdf.TEXT_ALIGN_LEFT):
    """Текст в прямоугольнике, по вертикали — по центру строки."""
    font = "tb" if bold else "tr"
    lines = value.count("\n") + 1
    height = size * 1.2 * lines
    top = rect.y0 + (rect.height - height) / 2 - 1
    box = pymupdf.Rect(rect.x0 + 2, top, rect.x1 - 2, top + height + 4)
    page.insert_textbox(box, value, fontsize=size, fontname=font, align=align, lineheight=1.2)


def frame_and_stamp(page, number, total):
    """Рамка листа и основная надпись (форма 2)."""
    left, right, top, bottom = 20 * MM, A4_W - 5 * MM, 5 * MM, A4_H - 5 * MM
    page.draw_rect(pymupdf.Rect(left, top, right, bottom), width=1.4)

    # основная надпись 185 × 40 мм в правом нижнем углу, 8 строк по 5 мм
    x0, y0 = right - 185 * MM, bottom - 40 * MM
    row = 5 * MM
    shape = page.new_shape()
    shape.draw_rect(pymupdf.Rect(x0, y0, right, bottom))
    # левая часть: графы 7 + 10 + 23 + 15 + 10 = 65 мм
    cols = [0, 7, 17, 40, 55, 65]
    for c in cols[1:]:
        # граница «Изм. | Лист» есть только в трёх верхних строках, ниже графа «Разраб.» шириной 17 мм
        y_end = y0 + 3 * row if c == 7 else bottom
        shape.draw_line((x0 + c * MM, y0), (x0 + c * MM, y_end))
    for r in range(1, 8):
        shape.draw_line((x0, y0 + r * row), (x0 + 65 * MM, y0 + r * row))
    # правая часть: шифр (3 строки), наименование 70 мм, литера/лист/листов 50 мм, организация
    shape.draw_line((x0 + 65 * MM, y0 + 3 * row), (right, y0 + 3 * row))
    shape.draw_line((x0 + 135 * MM, y0 + 3 * row), (x0 + 135 * MM, bottom))
    shape.draw_line((x0 + 135 * MM, y0 + 4 * row), (right, y0 + 4 * row))
    shape.draw_line((x0 + 135 * MM, y0 + 5 * row), (right, y0 + 5 * row))
    for c in (150, 165):
        shape.draw_line((x0 + c * MM, y0 + 3 * row), (x0 + c * MM, y0 + 5 * row))
    for c in (140, 145):
        shape.draw_line((x0 + c * MM, y0 + 4 * row), (x0 + c * MM, y0 + 5 * row))
    shape.finish(color=(0, 0, 0), width=0.8)
    shape.commit()

    def cell(c0, c1, r, value, size=8.5, align=pymupdf.TEXT_ALIGN_LEFT):
        text(page, pymupdf.Rect(x0 + c0 * MM, y0 + r * row, x0 + c1 * MM, y0 + (r + 1) * row), value, size, align=align)

    for (c0, c1), label in zip(zip(cols, cols[1:]), ["Изм.", "Лист", "№ докум.", "Подпись", "Дата"]):
        cell(c0, c1, 2, label, 7 if label == "Изм." else 8, pymupdf.TEXT_ALIGN_CENTER)
    for i, (role, name) in enumerate(PEOPLE):
        cell(0, 17, 3 + i, role)
        cell(17, 40, 3 + i, name)

    text(page, pymupdf.Rect(x0 + 65 * MM, y0, right, y0 + 3 * row), DOC_CODE.format(number), 14, align=pymupdf.TEXT_ALIGN_CENTER)
    text(page, pymupdf.Rect(x0 + 65 * MM, y0 + 3 * row, x0 + 135 * MM, bottom), TITLE, 10.5, align=pymupdf.TEXT_ALIGN_CENTER)
    cell(135, 150, 3, "Лит.", 9, pymupdf.TEXT_ALIGN_CENTER)
    cell(150, 165, 3, "Лист", 9, pymupdf.TEXT_ALIGN_CENTER)
    cell(165, 185, 3, "Листов", 9, pymupdf.TEXT_ALIGN_CENTER)
    cell(140, 145, 4, "У", 9, pymupdf.TEXT_ALIGN_CENTER)
    cell(150, 165, 4, str(number), 9, pymupdf.TEXT_ALIGN_CENTER)
    cell(165, 185, 4, str(total), 9, pymupdf.TEXT_ALIGN_CENTER)
    text(page, pymupdf.Rect(x0 + 135 * MM, y0 + 5 * row, right, bottom), ORG, 11, align=pymupdf.TEXT_ALIGN_CENTER)
    return pymupdf.Rect(left, top, right, y0)  # область для содержимого


def place_image(page, path, area):
    """Вписать картинку в область с сохранением пропорций, по центру."""
    pix = pymupdf.Pixmap(str(path))
    scale = min(area.width / pix.width, area.height / pix.height)
    w, h = pix.width * scale, pix.height * scale
    rect = pymupdf.Rect(area.x0 + (area.width - w) / 2, area.y0 + (area.height - h) / 2, 0, 0)
    rect.x1, rect.y1 = rect.x0 + w, rect.y0 + h
    page.insert_image(rect, filename=str(path))
    page.draw_rect(rect, width=0.5) if path.suffix == ".jpg" else None


def build():
    doc = pymupdf.open()
    for number, (title, images) in enumerate(SHEETS, start=1):
        page = doc.new_page(width=A4_W, height=A4_H)
        page.insert_font(fontname="tr", fontfile=str(FONT))
        page.insert_font(fontname="tb", fontfile=str(FONT_BOLD))
        content = frame_and_stamp(page, number, len(SHEETS))

        title_rect = pymupdf.Rect(content.x0 + 10 * MM, content.y0 + 12 * MM, content.x1 - 10 * MM, content.y0 + 30 * MM)
        text(page, title_rect, title, 14, bold=True, align=pymupdf.TEXT_ALIGN_CENTER)
        area = pymupdf.Rect(content.x0 + 8 * MM, title_rect.y1 + 6 * MM, content.x1 - 8 * MM, content.y1 - 8 * MM)

        paths = [ROOT / p for p in images]
        if len(paths) == 1:
            place_image(page, paths[0], area)
        else:
            # сетка 1 × N: скриншоты один под другим, с подписями
            gap = 6 * MM
            cell_h = (area.height - gap * (len(paths) - 1)) / len(paths)
            for i, p in enumerate(paths):
                cell = pymupdf.Rect(area.x0, area.y0 + i * (cell_h + gap), area.x1, area.y0 + i * (cell_h + gap) + cell_h)
                place_image(page, p, cell)
    doc.save(OUT, garbage=4, deflate=True, deflate_images=True)  # сжатие, иначе файл весит десятки МБ
    print(f"Готово: {OUT} ({len(SHEETS)} листов)")


if __name__ == "__main__":
    build()
