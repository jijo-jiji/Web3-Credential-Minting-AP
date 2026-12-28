"""python manage.py check_day [--date YYYY-MM-DD]: are any records of a sealed day missing?

Rebuilds the day's Merkle root from the records in the database and compares it with the root on
the contract. Read-only: changes no record, sends no transaction, needs no sealer key.
Ends with an error (exit code 1) unless the day is complete.
"""

from datetime import date, timedelta

from django.core.management.base import BaseCommand, CommandError

from coldchain.chain import ChainError, ChainNotConfigured, SealContract
from coldchain.dates import malaysia_today
from coldchain.day_check import DayCheck, Gap, check_day
from coldchain.verification import record_code

SHOWN = 10  # gaps and changed records listed before "and N more"


class Command(BaseCommand):
    help = "Check that no record of a sealed day was deleted or changed. Default: yesterday."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=date.fromisoformat,
                            help="The sealed Malaysia date to check, YYYY-MM-DD. Default: yesterday.")

    def handle(self, *args, date=None, **options):
        day = date or malaysia_today() - timedelta(days=1)
        try:
            check = check_day(day, SealContract.reader_from_settings())
        except ChainNotConfigured as err:
            raise CommandError(f"The chain isn't set up: {err}") from err
        except ChainError as err:
            raise CommandError(f"Day {day} wasn't checked: {err}") from err

        if check.other_contract:
            self.stdout.write(self.style.WARNING(
                f"WARN The seal names {check.contract_address}, not the contract in SEAL_CONTRACT_ADDRESS. "
                "Trust this result only if that was an earlier Immutal deployment."))
        if check.result == DayCheck.COMPLETE:
            self.stdout.write(self.style.SUCCESS(
                f"Day {day}: Complete. All {check.found} records are there and match the seal on "
                f"{check.contract_address}."))
            return
        if check.result == DayCheck.NOT_SEALED:
            claim = f" The database has it as {check.seal.status}." if check.seal else ""
            raise CommandError(f"Day {day}: Not sealed. {check.contract_address} holds no root for it, "
                               f"so nothing can be checked.{claim}")
        if check.result == DayCheck.UNFINISHED:
            raise CommandError(f"Day {day}: the root is on the contract, but the seal here is "
                               f"{check.seal.status}. Run seal_day --date {day} to finish it, then check again.")

        self.stdout.write(self.style.ERROR(f"Day {day}: INCOMPLETE. The records don't match the seal on "
                                           f"{check.contract_address}."))
        if check.seal is None:
            self.stdout.write("  The day was sealed, but its seal is missing from the database.")
        else:
            self.stdout.write(f"  Sealed: {check.expected}. Still here: {check.found}. "
                              f"Missing: {check.missing_count}. Changed: {len(check.changed)}.")
        for gap in check.missing[:SHOWN]:
            self.stdout.write(f"  Missing {_describe(gap, check.expected)}")
        self._more(len(check.missing), "gaps")
        for record in check.changed[:SHOWN]:
            self.stdout.write(f"  Changed {record_code(record)}")
        self._more(len(check.changed), "changed records")
        raise CommandError(f"Day {day} is not complete.")

    def _more(self, count: int, what: str) -> None:
        if count > SHOWN:
            self.stdout.write(f"  and {count - SHOWN} more {what}")


def _describe(gap: Gap, expected: int) -> str:
    """People count records from 1."""
    first, last = gap.first + 1, gap.last + 1
    text = f"record {first} of {expected}" if first == last else f"records {first} to {last} of {expected}"
    around = [f"{word} {record_code(record)}" for word, record in (("after", gap.before), ("before", gap.after)) if record]
    return f"{text} ({', '.join(around)})" if around else text
