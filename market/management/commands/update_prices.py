import logging
import time

from django.core.management.base import BaseCommand

from market.services import update_market_data
from trading.services import process_pending_limit_orders

logger = logging.getLogger("market")


class Command(BaseCommand):
    """python manage.py update_prices [--loop 60]

    Обновляет котировки и свечи из внешних API, затем исполняет лимитные заявки,
    до которых дошла цена. С --loop повторяет это каждые N секунд.
    Ход работы пишется в журнал (консоль + logs/cnc.log).
    """

    help = "Обновляет котировки и свечи из внешних API, исполняет лимитные заявки"

    def add_arguments(self, parser):
        """Аргумент --loop N: повторять каждые N секунд (0 — выполнить один раз)."""
        parser.add_argument(
            "--loop",
            type=int,
            default=0,
            metavar="SECONDS",
            help="Перезапускать каждые N секунд (0 = выполнить один раз)",
        )

    def handle(self, *args, **options):
        """Один или несколько циклов «обновить цены → исполнить заявки»."""
        while True:
            try:
                errors = update_market_data()
                executed = process_pending_limit_orders()
                if executed:
                    logger.info("Исполнено лимитных заявок: %d", executed)
                if not errors:
                    self.stdout.write(self.style.SUCCESS("Цены обновлены"))
            except Exception:
                # непредвиденная ошибка (например, база недоступна): пишем в журнал
                # и пробуем снова на следующем круге, а не останавливаем обновление цен
                if not options["loop"]:
                    raise
                logger.exception("Сбой цикла обновления цен, повтор через %d с", options["loop"])

            if not options["loop"]:
                break
            time.sleep(options["loop"])
