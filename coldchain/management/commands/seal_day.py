"""python manage.py seal_day [--date YYYY-MM-DD] (UC008).

The scheduler runs it at 00:05 Malaysia time to seal the previous day (REQ_F301). Until TBD-8
picks the scheduler, run it by hand or from cron, for example:

    5 0 * * *  cd /srv/immutal && venv/bin/python manage.py seal_day

For the demo, `--retries 0` reports a failure at once instead of retrying for 30 minutes.
"""

from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from coldchain.chain import ChainNotConfigured
from coldchain.dates import malaysia_today
from coldchain.models import Seal
from coldchain.sealing import seal_day


class Command(BaseCommand):
    help = "Seal one Malaysia date's records on the sealing contract (UC008). Default: yesterday."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=date.fromisoformat,
                            help="The Malaysia date to seal, YYYY-MM-DD. Default: yesterday.")
        parser.add_argument("--retries", type=int, default=None,
                            help="Retries after a failed try (default SEAL_RETRIES, 3).")

    def handle(self, *args, date=None, retries=None, **options):
        today = malaysia_today()
        day = date or today - timedelta(days=1)
        if day > today:
            raise CommandError(f"{day} hasn't happened yet in Malaysia.")
        if day == today:
            self.stderr.write(self.style.WARNING(
                f"Sealing today ({day}) before it ends: records saved later today go into tomorrow's seal."
            ))
        try:
            seal = seal_day(day, retries=retries)
        except ChainNotConfigured as err:
            raise CommandError(f"The chain isn't set up: {err}") from err

        if seal.status == Seal.Status.CONFIRMED:
            self.stdout.write(self.style.SUCCESS(
                f"Seal {day}: Confirmed. {seal.record_count} records, root {seal.merkle_root}, "
                f"transaction {seal.tx_hash or '(unknown)'}, block {seal.block_no or '(unknown)'}."
            ))
        elif seal.status == Seal.Status.NO_RECORDS:
            self.stdout.write(f"Seal {day}: No records to seal. Nothing was sent.")
        else:
            raise CommandError(f"Seal {day}: {seal.status}. {seal.error}")
