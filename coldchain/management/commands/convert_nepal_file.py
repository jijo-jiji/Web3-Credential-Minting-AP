"""python manage.py convert_nepal_file <logger file>: turns one logger file of the Nepal
vaccine-carrier dataset into a file the record import (UC004) takes, for the FYP1 demo.

The dataset is "Long-range freeze-preventive vaccine carriers in Nepal: thermal data" by
Alexandra Sibole, Steven Diesburg and Sandeep Kumar, Mendeley Data, V1, 2021,
DOI 10.17632/j277dvs69g.1, licence CC BY 4.0: credit them wherever the data is shown.

Each of its files is one LogTag TRIX-8 logger's export, named like
"1000820981DHADAO3LS Started 5-13-2018, Finished 5-23-2018.csv", with the columns Index, Date
(M/D/YYYY), Time (h:mm:ss AM/PM), "Readings (°C)" and Type, in Windows-1252 text. Most readings
above 8 °C come from carriers sitting idle at room temperature, not real excursions, so don't
present them as excursions.
"""

import csv
import re
from datetime import datetime
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

# The columns the record import needs (REQ_F202).
IMPORT_COLUMNS = ("logger_id", "product_code", "location", "timestamp", "temperature_c")


class Command(BaseCommand):
    help = (
        "Turns one logger file of the Nepal vaccine-carrier dataset (DOI 10.17632/j277dvs69g.1) "
        "into a .csv file with the columns the record import needs."
    )

    def add_arguments(self, parser):
        parser.add_argument("file", help="A logger file from the Nepal dataset (.csv).")
        parser.add_argument(
            "--out", help='Where to write the import file. Default: next to the input, ending in " import.csv".'
        )
        parser.add_argument(
            "--logger",
            help="The logger_id. Default: the serial number at the start of the file name, such as 1000820981.",
        )
        parser.add_argument(
            "--product", default="HBV-01", help="A product code of the importing company (default: HBV-01)."
        )
        parser.add_argument(
            "--location",
            default="Vaccine carrier, Nepal health post",
            help='The location column (default: "Vaccine carrier, Nepal health post").',
        )
        parser.add_argument(
            "--utc-offset",
            default="+05:45",
            help="The time zone of the file's times. The files don't say, so the default is Nepal "
            "time, +05:45. Give +08:00 to show the same clock times in Malaysia time.",
        )

    def handle(self, *args, **options):
        source = Path(options["file"])
        if not source.is_file():
            raise CommandError(f"There is no file {source}.")
        offset = options["utc_offset"]
        if not re.fullmatch(r"[+-]\d{2}:\d{2}", offset):
            raise CommandError("Give --utc-offset as +HH:MM or -HH:MM, for example +05:45.")
        logger_id = options["logger"] or _serial_number(source.name)
        target = Path(options["out"]) if options["out"] else source.with_name(f"{source.stem} import.csv")

        readings = _read_logger_file(source)
        with target.open("w", encoding="utf-8", newline="") as out:
            writer = csv.writer(out)
            writer.writerow(IMPORT_COLUMNS)
            for date_text, time_text, temperature in readings:
                writer.writerow(
                    [
                        logger_id,
                        options["product"],
                        options["location"],
                        _timestamp(date_text, time_text, offset),
                        temperature,
                    ]
                )
        self.stdout.write(f"Wrote {len(readings)} readings of logger {logger_id} to {target}")


def _serial_number(file_name: str) -> str:
    match = re.match(r"\d+", file_name)
    if not match:
        raise CommandError("The file name doesn't start with the logger's serial number: give --logger.")
    return match.group()


def _read_logger_file(path: Path) -> list[tuple[str, str, str]]:
    """The date, time and reading of each row, as text."""
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")  # LogTag writes the ° sign as one byte
    rows = list(csv.reader(text.splitlines()))
    if not rows:
        raise CommandError(f"{path.name} is empty.")
    header = [name.strip().lower() for name in rows[0]]
    try:
        date_at, time_at = header.index("date"), header.index("time")
        reading_at = next(i for i, name in enumerate(header) if name.startswith("readings"))
    except (ValueError, StopIteration):
        raise CommandError(
            f"{path.name} doesn't have the Date, Time and Readings columns of a LogTag export."
        ) from None

    def cell(row: list[str], index: int) -> str:
        return row[index].strip() if index < len(row) else ""

    return [
        (cell(row, date_at), cell(row, time_at), cell(row, reading_at))
        for row in rows[1:]
        if any(value.strip() for value in row)
    ]


def _timestamp(date_text: str, time_text: str, offset: str) -> str:
    """5/13/2018 and 10:47:45 AM become 2018-05-13T10:47:45+05:45. A date or time that can't be
    read is passed on as it is, and the import rejects that row with its reason."""
    try:
        moment = datetime.strptime(f"{date_text} {time_text}", "%m/%d/%Y %I:%M:%S %p")
    except ValueError:
        return f"{date_text} {time_text}".strip()
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + offset
