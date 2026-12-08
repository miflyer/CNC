"""Сериализация истории сделок в файлы для скачивания: JSON, XML и двоичный формат.

    TradeSerializer (абстрактный)
    ├── JsonTradeSerializer    — текст JSON, модуль json
    ├── XmlTradeSerializer     — текст XML, модуль xml.etree.ElementTree
    └── BinaryTradeSerializer  — двоичный формат, модуль pickle

Общая часть (какие поля выгружать и в каком виде) написана один раз
в базовом классе; наследники отличаются только форматом записи и чтения.
Вьюха выбирает класс по расширению через get_serializer() и дальше
работает с ним через общий интерфейс — это полиморфизм и паттерн «Стратегия».
"""

import json
import pickle
import xml.etree.ElementTree as ET
from abc import ABC, abstractmethod

FIELDS = ("id", "created_at", "asset", "side", "quantity", "price", "total")


class TradeSerializer(ABC):
    """Превращает список сделок в байты файла и обратно."""

    extension = ""
    content_type = "application/octet-stream"

    @staticmethod
    def to_record(trade):
        """Сделка -> словарь простых типов. Деньги и количество — строками,
        чтобы не потерять точность Decimal (у float её нет)."""
        return {
            "id": trade.pk,
            "created_at": trade.created_at.isoformat(),
            "asset": trade.asset.symbol,
            "side": trade.side,
            "quantity": str(trade.quantity.normalize()),
            "price": str(trade.price.normalize()),
            "total": str(trade.total),
        }

    def serialize(self, trades):
        """Список сделок -> байты файла."""
        return self.dump([self.to_record(t) for t in trades])

    @abstractmethod
    def dump(self, records):
        """Список словарей -> байты (свой формат у каждого наследника)."""

    @abstractmethod
    def load(self, data):
        """Байты -> список словарей (обратная операция, десериализация)."""


class JsonTradeSerializer(TradeSerializer):
    """JSON: читается и человеком, и любой программой."""

    extension = "json"
    content_type = "application/json"

    def dump(self, records):
        return json.dumps({"trades": records}, ensure_ascii=False, indent=2).encode("utf-8")

    def load(self, data):
        return json.loads(data.decode("utf-8"))["trades"]


class XmlTradeSerializer(TradeSerializer):
    """XML: <trades><trade id="1"><asset>BTC</asset>...</trade></trades>."""

    extension = "xml"
    content_type = "application/xml"

    def dump(self, records):
        root = ET.Element("trades")
        for record in records:
            node = ET.SubElement(root, "trade", id=str(record["id"]))
            for field in FIELDS[1:]:
                ET.SubElement(node, field).text = record[field]
        ET.indent(root)
        return ET.tostring(root, encoding="utf-8", xml_declaration=True)

    def load(self, data):
        root = ET.fromstring(data)
        records = []
        for node in root.findall("trade"):
            record = {"id": int(node.get("id"))}
            record.update({field: node.findtext(field) for field in FIELDS[1:]})
            records.append(record)
        return records


class BinaryTradeSerializer(TradeSerializer):
    """Двоичная сериализация стандартным модулем pickle.

    Только для выгрузки: загружать pickle-файлы, присланные пользователями,
    нельзя — при чтении pickle может выполнить произвольный код.
    """

    extension = "bin"
    content_type = "application/octet-stream"

    def dump(self, records):
        return pickle.dumps(records, protocol=pickle.HIGHEST_PROTOCOL)

    def load(self, data):
        return pickle.loads(data)  # noqa: S301 — читаем только собственные файлы (в тестах)


SERIALIZERS = {cls.extension: cls for cls in (JsonTradeSerializer, XmlTradeSerializer, BinaryTradeSerializer)}


def get_serializer(fmt):
    """Простая фабрика: сериализатор по расширению ('json', 'xml', 'bin') или None."""
    cls = SERIALIZERS.get(fmt)
    return cls() if cls else None
