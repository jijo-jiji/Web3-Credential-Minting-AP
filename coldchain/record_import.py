"""Record import (UC004): check an uploaded file, then save its rows as readings.

- REQ_F201: .csv and .xlsx files of up to 20 MB. spreadsheets.py reads them.
- REQ_F202: every row is checked. The good ones are saved, and each rejected row is kept with
  its reason, for the import page and the download.
- REQ_F203: a reading already saved for the same logger and time is skipped.
- REQ_F205: each new record gets its fingerprint in give_fingerprints(), where Azizi's code
  (UC006) plugs in.
- REQ_F206: the import only adds records. It never changes or deletes one.
- REQ_NF02: the rows are saved in batches, in the background, so a 20 MB file finishes within
  3 minutes and the page can show progress.
- REQ_NF04: everything happens inside the operator's own company.
"""

import csv
import logging
import math
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal
from itertools import islice
from typing import Any

from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from .background import run_in_background
from .dates import MALAYSIA
from .models import Company, DataLogger, ImportRejectedRow, Product, Record, RecordImport
from .spreadsheets import FileProblem, cell_text, check_name_and_size, open_table

log = logging.getLogger(__name__)

Status = RecordImport.Status

# REQ_F202: the columns every file needs, in the order the import page shows them.
REQUIRED_COLUMNS = ("logger_id", "product_code", "location", "timestamp", "temperature_c")

PREVIEW_ROWS = 10
REJECTED_ROWS_PAGE_SIZE = 25
# Rows saved together. Each batch is one short database transaction, and the progress moves on
# after each one.
BATCH_SIZE = 2000
# An import whose progress hasn't moved for this long has stopped (see background.py).
STALLED_AFTER = timedelta(minutes=5)

# The longest values the database takes: DataLogger.code, Product.code and Record.location.
MAX_LENGTHS = {"logger_id": 60, "product_code": 40, "location": 200}
# A reading outside this range can't be a real temperature in a cold chain.
LOWEST_C = Decimal("-100")
HIGHEST_C = Decimal("100")
HUNDREDTH = Decimal("0.01")

FAILED_MESSAGE = (
    "The import stopped because of an error on the server. The readings saved before it stopped "
    "are kept. Import the file again to add the rest: the readings already saved are skipped."
)
STALLED_MESSAGE = (
    "The import stopped before it finished, probably because the server restarted. The readings "
    "saved before it stopped are kept. Import the file again to add the rest: the readings "
    "already saved are skipped."
)


@dataclass
class Reading:
    """A row that passed every check (REQ_F202), ready to be saved."""

    logger_code: str
    product: Product
    location: str
    recorded_at: datetime
    temperature_c: Decimal


# ---------- Uploading and checking a file ----------


def create_import(upload, company: Company, user) -> RecordImport:
    """Checks an uploaded file and keeps it, ready for the operator to start (REQ_F201).

    Raises FileProblem if the file can't be imported. No record is saved yet.
    """
    check_name_and_size(upload.name, upload.size)
    products = _products_of(company)
    with open_table(upload.file, upload.name) as table:
        positions = column_positions(table.columns)
        preview = []
        for number, cells in table.rows:
            _, problem = check_row(cells, positions, products)
            preview.append({"row": number, "values": row_values(cells, positions), "problem": problem})
            if len(preview) == PREVIEW_ROWS:
                break
        if not preview:
            raise FileProblem("The file has column names but no rows of readings.")
        columns, rows_expected = table.columns, table.rows_expected

    record_import = RecordImport(
        company=company,
        uploaded_by=user,
        file_name=upload.name[:255],
        file_size=upload.size,
        columns=columns,
        preview=preview,
        rows_expected=rows_expected,
    )
    record_import.file.save(upload.name, upload, save=False)
    record_import.save()
    return record_import


def column_positions(columns: list[str]) -> dict[str, int]:
    """Where each required column is (REQ_F202). The names match whatever their case and the
    spaces around them. Other columns are ignored."""
    positions: dict[str, int] = {}
    for index, name in enumerate(columns):
        key = name.strip().lower()
        if key in REQUIRED_COLUMNS:
            if key in positions:
                raise FileProblem(f"The file has two {key} columns. Keep one, then choose the file again.")
            positions[key] = index
    missing = [column for column in REQUIRED_COLUMNS if column not in positions]
    if missing:
        found = ", ".join(name for name in columns if name)
        raise FileProblem(
            f"The file's first row must name the columns {_and_list(REQUIRED_COLUMNS)}. "
            f"It has no {_and_list(missing)} column{'s' if len(missing) > 1 else ''}. "
            f"Its first row has: {_short(found, 120)}."
        )
    return positions


def ignored_columns(columns: list[str]) -> list[str]:
    """The file's other columns, which aren't imported."""
    return [name for name in columns if name and name.strip().lower() not in REQUIRED_COLUMNS]


def check_row(cells: tuple, positions: dict[str, int], products: dict[str, Product]) -> tuple[Reading | None, str]:
    """REQ_F202: checks a row's five values. Returns the reading, or None and why the row is
    rejected (every problem, not only the first)."""

    def value(column: str) -> Any:
        index = positions[column]
        return cells[index] if index < len(cells) else None

    problems: list[str] = []
    logger_code = _text(value("logger_id"), "logger_id", problems)
    product_code = _text(value("product_code"), "product_code", problems)
    location = _text(value("location"), "location", problems)
    product = products.get(product_code) if product_code else None
    if product_code and product is None:
        # The same words as the dashboard's product filter. A product is added by the company
        # admin (UC013), so an unknown code is a mistake in the file.
        problems.append(f'Your company has no product with the code "{_short(product_code)}".')
    recorded_at = _timestamp(value("timestamp"), problems)
    temperature = _temperature(value("temperature_c"), problems)
    if problems:
        return None, " ".join(problems)
    return Reading(logger_code, product, location, recorded_at, temperature), ""


def row_values(cells: tuple, positions: dict[str, int]) -> dict[str, str]:
    """A row's five values as text, as in the file: for the preview and the rejected rows."""
    values = {}
    for column in REQUIRED_COLUMNS:
        index = positions[column]
        values[column] = _short(cell_text(cells[index] if index < len(cells) else None), 1000)
    return values


def _text(value: Any, column: str, problems: list[str]) -> str:
    text = cell_text(value).strip()
    if not text:
        problems.append(f"{column} is empty.")
    elif len(text) > MAX_LENGTHS[column]:
        problems.append(f"{column} is longer than {MAX_LENGTHS[column]} characters.")
        return ""
    return text


_ISO_TIME = re.compile(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:?\d{2})?")
_DAY_FIRST_TIME = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4})[ T](\d{1,2}):(\d{2})(?::(\d{2}))?")


def parse_timestamp(text: str) -> datetime | None:
    """A date and time written as ISO 8601 (2027-03-02 17:20, 2027-03-02T17:20:00+08:00) or as
    the app shows it, day first (02/03/2027 17:20). Seconds are optional. None if it's neither."""
    try:
        if _ISO_TIME.fullmatch(text):
            return datetime.fromisoformat(text)
        if match := _DAY_FIRST_TIME.fullmatch(text):
            day, month, year, hour, minute, second = match.groups()
            return datetime(int(year), int(month), int(day), int(hour), int(minute), int(second or 0))
    except ValueError:  # A date or time that doesn't exist, such as 31/02/2027 or 25:00
        return None
    return None


def _timestamp(value: Any, problems: list[str]) -> datetime | None:
    if isinstance(value, datetime):  # An Excel date and time cell
        moment = value
    elif isinstance(value, date):
        problems.append("timestamp has a date but no time.")
        return None
    elif isinstance(value, time):
        problems.append("timestamp has a time but no date.")
        return None
    else:
        text = cell_text(value).strip()
        if not text:
            problems.append("timestamp is empty.")
            return None
        moment = parse_timestamp(text)
        if moment is None:
            problems.append(
                f'timestamp "{_short(text)}" isn\'t a date and time. Use YYYY-MM-DD HH:mm or '
                "DD/MM/YYYY HH:mm, for example 2027-03-02 17:20."
            )
            return None
    # Assumption, for the team to confirm: a time without an offset is Malaysia time.
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=MALAYSIA)
    try:
        moment.astimezone(dt_timezone.utc)
    except OverflowError:  # For example year 1 with a positive offset
        problems.append("timestamp is out of range.")
        return None
    return moment


_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)")


def _temperature(value: Any, problems: list[str]) -> Decimal | None:
    text = cell_text(value).strip()
    if not text:
        problems.append("temperature_c is empty.")
        return None
    number = None
    if isinstance(value, bool):
        pass
    elif isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, float):
        if math.isfinite(value):
            number = Decimal(repr(value))
    elif _NUMBER.fullmatch(text):
        number = Decimal(text)
    if number is None:
        problems.append(f'temperature_c "{_short(text)}" isn\'t a number. Use a point for decimals, for example 4.5.')
        return None
    if not LOWEST_C <= number <= HIGHEST_C:
        problems.append(f"temperature_c {_short(text)} is outside {LOWEST_C} to {HIGHEST_C} °C.")
        return None
    rounded = number.quantize(HUNDREDTH)
    if rounded != number:
        # Rounding would change the reading, and a record keeps exactly what was measured.
        problems.append(f"temperature_c {_short(text)} has more than 2 decimal places.")
        return None
    return rounded


# ---------- Running an import ----------


def start_import(record_import: RecordImport) -> bool:
    """Starts a Ready import in the background (REQ_NF02). False if it had already started."""
    now = timezone.now()
    started = RecordImport.objects.filter(pk=record_import.pk, status=Status.READY).update(
        status=Status.IMPORTING, started_at=now, updated_at=now
    )
    if started:
        run_in_background(run_import, record_import.pk, name=f"immutal-import-{record_import.pk}")
    return bool(started)


def run_import(import_id: int) -> None:
    """Saves the rows of a started import as readings (UC004). Runs in the background."""
    record_import = RecordImport.objects.select_related("company").get(pk=import_id)
    try:
        # TODO(TBD-8): file.path works while the job runs on the web server's own disk. A job
        # runner on another machine would need shared storage.
        with open(record_import.file.path, "rb") as file, open_table(file, record_import.file_name) as table:
            saver = _BatchSaver(record_import, column_positions(table.columns))
            for rows in _in_batches(table.rows, BATCH_SIZE):
                if not saver.save(rows):
                    return  # It was marked Failed meanwhile (mark_if_stalled).
        _end(import_id, Status.DONE)
    except FileProblem as problem:
        # Something in the file past the rows checked at upload, such as a broken CSV line.
        _end(import_id, Status.FAILED, f"{problem} The readings saved before it stopped are kept.")
    except Exception:
        log.exception("Record import %s failed", import_id)
        _end(import_id, Status.FAILED, FAILED_MESSAGE)
    finally:
        _delete_file(record_import)


class _BatchSaver:
    """Saves an import's rows one batch at a time, and keeps its counts up to date."""

    def __init__(self, record_import: RecordImport, positions: dict[str, int]):
        self.record_import = record_import
        self.company = record_import.company
        self.positions = positions
        self.products = _products_of(self.company)
        self.loggers = {logger.code: logger for logger in DataLogger.objects.filter(company=self.company)}
        self.rows_done = self.saved = self.duplicates = self.rejected = 0

    def save(self, rows: list[tuple[int, tuple]]) -> bool:
        """Saves one batch of rows. False if the import was marked Failed meanwhile."""
        readings, rejected_rows = [], []
        for number, cells in rows:
            reading, problem = check_row(cells, self.positions, self.products)
            if reading is not None:
                readings.append(reading)
            else:
                # REQ_F202: every rejected row is kept with its reason.
                rejected_rows.append(
                    ImportRejectedRow(
                        record_import=self.record_import,
                        row_number=number,
                        reason=problem,
                        values=row_values(cells, self.positions),
                    )
                )
        records, duplicates = self._new_records(readings)
        saved, saved_meanwhile = _insert(records)
        ImportRejectedRow.objects.bulk_create(rejected_rows)

        self.rows_done += len(rows)
        self.saved += saved
        self.duplicates += duplicates + saved_meanwhile
        self.rejected += len(rejected_rows)
        # The page polls these counts to show the progress (REQ_NF02).
        updated = RecordImport.objects.filter(pk=self.record_import.pk, status=Status.IMPORTING).update(
            rows_done=self.rows_done,
            saved_count=self.saved,
            duplicate_count=self.duplicates,
            rejected_count=self.rejected,
            updated_at=timezone.now(),
        )
        return updated == 1

    # REQ_F203
    def _new_records(self, readings: list[Reading]) -> tuple[list[Record], int]:
        """The readings that aren't saved yet, as new records, and how many were skipped.

        A reading is the same as another when its logger and time are the same, whatever the
        temperature: the first one saved is kept, and is never changed (REQ_F206).
        """
        unique: list[Reading] = []
        seen: set[tuple[str, datetime]] = set()
        for reading in readings:
            # Times with different offsets for the same moment are equal, so they match too.
            key = (reading.logger_code, reading.recorded_at)
            if key not in seen:
                seen.add(key)
                unique.append(reading)
        duplicates = len(readings) - len(unique)
        if not unique:
            return [], duplicates

        loggers = {reading.logger_code: self._logger(reading) for reading in unique}
        times = [reading.recorded_at for reading in unique]
        # Saved by an earlier batch of this file, an earlier import, or another user.
        saved_before = set(
            Record.objects.filter(
                record_type=Record.Type.READING,
                logger__in=list(loggers.values()),
                recorded_at__gte=min(times),
                recorded_at__lte=max(times),
            ).values_list("logger_id", "recorded_at")
        )

        records = []
        for reading in unique:
            data_logger = loggers[reading.logger_code]
            if (data_logger.pk, reading.recorded_at) in saved_before:
                duplicates += 1
                continue
            records.append(
                Record(
                    company=self.company,
                    product=reading.product,
                    logger=data_logger,
                    record_type=Record.Type.READING,
                    recorded_at=reading.recorded_at,
                    temperature_c=reading.temperature_c,
                    location=reading.location,
                    # status is Pending Seal, and created_at is now: the day it's imported.
                )
            )
        return records, duplicates

    def _logger(self, reading: Reading) -> DataLogger:
        """The company's logger with this ID. One the company hasn't used before is added, since
        no use case has a screen for adding loggers. It takes the location of its first row."""
        found = self.loggers.get(reading.logger_code)
        if found is None:
            found, _ = DataLogger.objects.get_or_create(
                company=self.company, code=reading.logger_code, defaults={"location": reading.location}
            )
            self.loggers[reading.logger_code] = found
        return found


def _insert(records: list[Record]) -> tuple[int, int]:
    """Saves new records. Returns how many were saved, and how many turned out to have been
    saved by someone else at the same moment (REQ_F203)."""
    if not records:
        return 0, 0
    give_fingerprints(records)
    # TODO(UC014, FYP2): check each new reading against its product's temperature rule and
    # flag the ones outside it (REQ_F503).
    try:
        with transaction.atomic():
            _insert_all(records)
        return len(records), 0
    except IntegrityError:
        # Another import saved some of these readings between our check and now, and the
        # database's unique constraint stopped them being saved twice. Save the rest one by one.
        saved = 0
        for record in records:
            record.pk = None
            try:
                with transaction.atomic():
                    record.save(force_insert=True)
                saved += 1
            except IntegrityError:
                pass
        return saved, len(records) - saved


# REQ_NF02
def _insert_all(records: list[Record]) -> None:
    """Saves new records with one INSERT statement run for every row (executemany).

    Record.objects.bulk_create does the same, but builds its SQL value by value in Django's query
    compiler, which took about 70% of a big import's time: a 20 MB .xlsx file of 920,000 rows
    took 4 minutes, over the 3-minute limit. This converts each value with the same field method
    bulk_create uses (get_db_prep_save), so what's saved is the same, and builds the statement
    once. Like bulk_create, it doesn't call save() or send signals. Unlike it, the records don't
    get their IDs: nothing in the import needs them.
    """
    fields = [field for field in Record._meta.concrete_fields if not field.primary_key]
    quote = connection.ops.quote_name
    sql = "INSERT INTO {} ({}) VALUES ({})".format(
        quote(Record._meta.db_table),
        ", ".join(quote(field.column) for field in fields),
        ", ".join(["%s"] * len(fields)),
    )
    rows = [
        [field.get_db_prep_save(field.pre_save(record, True), connection) for field in fields]
        for record in records
    ]
    with connection.cursor() as cursor:
        cursor.executemany(sql, rows)


# REQ_F205
def give_fingerprints(records: list[Record]) -> None:
    """Where every new record gets its salted SHA-256 fingerprint, just before it's saved.

    TODO(UC006, Azizi): call the fingerprint code here. It gets one batch of new readings
    (unsaved Record objects, up to BATCH_SIZE of them) and should fill in each one's salt and
    fingerprint. The records don't get their IDs when they're saved (see _insert_all), so the
    fingerprint shouldn't need one; if it must, look the saved records up by logger and
    recorded_at after the insert. Until then both fields stay empty.
    """


def mark_if_stalled(record_import: RecordImport) -> RecordImport:
    """An import that hasn't moved for 5 minutes has stopped, for example because the server
    restarted. Mark it Failed, instead of showing it as importing for ever."""
    if record_import.status == Status.IMPORTING and timezone.now() - record_import.updated_at > STALLED_AFTER:
        _end(record_import.pk, Status.FAILED, STALLED_MESSAGE)
        _delete_file(record_import)
        record_import.refresh_from_db()
    return record_import


def cancel_import(record_import: RecordImport) -> bool:
    """Removes an import that hasn't started, with its file. One that has started stays, since
    its readings are saved for good (REQ_F206). False if it had started."""
    deleted, _ = RecordImport.objects.filter(pk=record_import.pk, status=Status.READY).delete()
    if deleted:
        _delete_file(record_import, row_exists=False)
    return bool(deleted)


def _end(import_id: int, status: str, error: str = "") -> None:
    now = timezone.now()
    RecordImport.objects.filter(pk=import_id, status=Status.IMPORTING).update(
        status=status, error=error, finished_at=now, updated_at=now
    )


def _delete_file(record_import: RecordImport, row_exists: bool = True) -> None:
    """The uploaded file is only needed until the import ends."""
    if not record_import.file:
        return
    try:
        record_import.file.delete(save=False)
    except OSError:
        # On Windows a file still open elsewhere can't be deleted. Leave it: it does no harm.
        log.warning("Couldn't delete the file of record import %s", record_import.pk, exc_info=True)
        return
    if row_exists:
        RecordImport.objects.filter(pk=record_import.pk).update(file="")


# ---------- Answers for the API ----------


def import_as_json(record_import: RecordImport) -> dict:
    """An import's status, progress and counts: the shape of RecordImport in frontend/lib/types.ts."""
    user = record_import.uploaded_by
    return {
        "id": record_import.pk,
        "file_name": record_import.file_name,
        "file_size": record_import.file_size,
        "status": record_import.status,
        "uploaded_by": user.get_full_name() or user.username,
        "ignored_columns": ignored_columns(record_import.columns),
        "preview": record_import.preview,
        "rows_expected": record_import.rows_expected,
        "rows_done": record_import.rows_done,
        "saved": record_import.saved_count,
        "duplicates": record_import.duplicate_count,
        "rejected": record_import.rejected_count,
        "error": record_import.error,
        "created_at": _iso(record_import.created_at),
        "started_at": _iso(record_import.started_at),
        "finished_at": _iso(record_import.finished_at),
    }


def rejected_rows_page(record_import: RecordImport, page: int) -> dict:
    """One page of 25 rejected rows, in the file's order (REQ_F202)."""
    rows = record_import.rejected_rows.order_by("row_number")
    start = (page - 1) * REJECTED_ROWS_PAGE_SIZE
    return {
        "count": rows.count(),
        "page": page,
        "page_size": REJECTED_ROWS_PAGE_SIZE,
        "results": [
            {"row": row.row_number, "reason": row.reason, "values": row.values}
            for row in rows[start : start + REJECTED_ROWS_PAGE_SIZE]
        ],
    }


class _Line:
    """Lets csv.writer hand back each line instead of writing it to a file."""

    def write(self, line: str) -> str:
        return line


def rejected_rows_csv(record_import: RecordImport) -> Iterator[str]:
    """Every rejected row with its reason, as CSV lines, to fix and import again (REQ_F202).

    It starts with a byte order mark, so that Excel reads it as UTF-8 (a reason can hold °C).
    """
    writer = csv.writer(_Line())
    yield "﻿" + writer.writerow(["row", "reason", *REQUIRED_COLUMNS])
    for row in record_import.rejected_rows.order_by("row_number").iterator(chunk_size=BATCH_SIZE):
        yield writer.writerow([row.row_number, row.reason, *(row.values.get(column, "") for column in REQUIRED_COLUMNS)])


# ---------- Small helpers ----------


def _products_of(company: Company) -> dict[str, Product]:
    return {product.code: product for product in Product.objects.filter(company=company)}


def _in_batches(rows: Iterable, size: int) -> Iterator[list]:
    iterator = iter(rows)
    while batch := list(islice(iterator, size)):
        yield batch


def _and_list(items) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _short(text: str, limit: int = 40) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _iso(moment: datetime | None) -> str | None:
    """ISO 8601 in Malaysia time, for example 2027-03-02T17:30:00+08:00 (API conventions)."""
    return timezone.localtime(moment).isoformat(timespec="seconds") if moment else None
