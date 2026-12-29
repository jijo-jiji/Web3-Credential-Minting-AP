"""Reading the rows of an uploaded .csv or .xlsx file (UC004, REQ_F201).

This module only knows about file formats. What a row must hold, and what happens to it, is in
record_import.py.
"""

import codecs
import csv
import io
import math
import zipfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, BinaryIO

from openpyxl import load_workbook

# REQ_F201: .csv and .xlsx files of up to 20 MB.
FILE_TYPES = (".csv", ".xlsx")
MAX_FILE_SIZE = 20 * 1024 * 1024

# An .xlsx file is a zip of XML files. A 20 MB one unpacks to a few hundred MB at most, so
# anything bigger is not a real spreadsheet (a "zip bomb") and is refused before it's read.
MAX_UNPACKED_XLSX_SIZE = 1024 * 1024 * 1024

_CHUNK = 1024 * 1024


class FileProblem(Exception):
    """The file as a whole can't be imported. The message says why, in plain words."""


@dataclass
class Table:
    """A file's column names (its first row) and its other rows."""

    columns: list[str]
    # Each row with its number as the spreadsheet shows it (the column names are row 1).
    # Empty rows are left out.
    rows: Iterator[tuple[int, tuple[Any, ...]]]
    # About how many rows the file has, for the progress bar, or None if the file doesn't say.
    rows_expected: int | None


def check_name_and_size(file_name: str, size: int) -> None:
    """REQ_F201: only .csv and .xlsx files, of up to 20 MB."""
    kind = Path(file_name).suffix.lower()
    if kind == ".xls":
        raise FileProblem(
            "Old Excel files (.xls) can't be read. In Excel, save the file as .xlsx or .csv, "
            "then choose it again."
        )
    if kind not in FILE_TYPES:
        raise FileProblem("Choose a .csv or .xlsx file.")
    if size == 0:
        raise FileProblem("The file is empty.")
    if size > MAX_FILE_SIZE:
        # Rounded up, so that a file just over the limit doesn't read as "20.0 MB".
        megabytes = math.ceil(size / 1024 / 1024 * 10) / 10
        raise FileProblem(
            f"The file is {megabytes:.1f} MB, over the 20 MB limit. Split it into smaller files."
        )


@contextmanager
def open_table(file: BinaryIO, file_name: str) -> Iterator[Table]:
    """Reads a .csv or .xlsx file row by row. `file` must be open in binary mode and seekable.

    Raises FileProblem if the file can't be read.
    """
    if Path(file_name).suffix.lower() == ".xlsx":
        with _open_xlsx(file) as table:
            yield table
    else:
        with _open_csv(file) as table:
            yield table


def cell_text(value: Any) -> str:
    """A cell's value as text, as the spreadsheet would show it: for the preview and for the
    list of rejected rows."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, float):
        # Excel stores every number as a float: a logger ID of 1000820981 comes back as
        # 1000820981.0, and should read as typed.
        return str(int(value)) if value.is_integer() else repr(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, (date, time)):
        return value.isoformat()
    return str(value)


def _is_empty(cells: tuple | list) -> bool:
    return all(value is None or (isinstance(value, str) and not value.strip()) for value in cells)


# ---------- CSV ----------


@contextmanager
def _open_csv(file: BinaryIO) -> Iterator[Table]:
    encoding, line_count = _scan_csv(file)
    text = io.TextIOWrapper(file, encoding=encoding, errors="replace", newline="")
    try:
        first_line = text.readline()
        text.seek(0)
        reader = csv.reader(text, delimiter=_delimiter(first_line))
        try:
            header = next(reader, None)
        except csv.Error as error:
            raise FileProblem(f"The file couldn't be read as a CSV file ({error}).") from None
        if header is None or _is_empty(header):
            raise FileProblem("The file's first row is empty. It must name the columns.")
        yield Table(
            columns=[name.strip() for name in header],
            rows=_csv_rows(reader),
            rows_expected=max(line_count - 1, 0),
        )
    finally:
        # Leave the file itself open: whoever opened it closes it.
        text.detach()


def _scan_csv(file: BinaryIO) -> tuple[str, int]:
    """The file's text encoding, and how many lines it has (for the progress bar).

    Excel's "CSV UTF-8" and most systems write UTF-8. Excel's plain "CSV" on Windows writes
    Windows-1252, where for example the ° sign is one byte that isn't valid UTF-8.
    """
    decoder = codecs.getincrementaldecoder("utf-8")()
    is_utf8 = True
    lines = 0
    last = b""
    file.seek(0)
    while chunk := file.read(_CHUNK):
        lines += chunk.count(b"\n")
        last = chunk[-1:]
        if is_utf8:
            try:
                decoder.decode(chunk)
            except UnicodeDecodeError:
                is_utf8 = False
    if is_utf8:
        try:
            decoder.decode(b"", final=True)
        except UnicodeDecodeError:
            is_utf8 = False
    if last and last != b"\n":
        lines += 1  # The last line has no line break after it.
    file.seek(0)
    # utf-8-sig also drops the byte order mark that Excel puts at the start of "CSV UTF-8".
    return ("utf-8-sig" if is_utf8 else "cp1252"), lines


def _delimiter(first_line: str) -> str:
    """Commas, unless the first row is clearly split by semicolons or tabs, as some Excel
    settings save it."""
    counts = {delimiter: first_line.count(delimiter) for delimiter in (",", ";", "\t")}
    best = max(counts, key=counts.get)
    return best if counts[best] > 0 else ","


def _csv_rows(reader) -> Iterator[tuple[int, tuple[Any, ...]]]:
    try:
        for number, cells in enumerate(reader, start=2):
            if not _is_empty(cells):
                yield number, tuple(cells)
    except csv.Error as error:
        raise FileProblem(f"The file couldn't be read as a CSV file ({error}).") from None


# ---------- Excel ----------


@contextmanager
def _open_xlsx(file: BinaryIO) -> Iterator[Table]:
    _check_unpacked_size(file)
    try:
        # read_only reads the sheet as it goes, instead of loading it all into memory first.
        # data_only gives a formula's last result instead of the formula.
        workbook = load_workbook(file, read_only=True, data_only=True)
    except Exception:
        # A damaged file can fail in many ways inside openpyxl. All of them mean the same.
        raise FileProblem(_NOT_AN_XLSX) from None
    try:
        if not workbook.worksheets:
            raise FileProblem("The workbook has no sheets.")
        # The first sheet is read. Others are ignored.
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        header = next(rows, None)
        if header is None or _is_empty(header):
            raise FileProblem("The first sheet's first row is empty. It must name the columns.")
        # max_row comes from the size the file states. Files written by some programs leave it out.
        max_row = sheet.max_row
        yield Table(
            columns=[cell_text(name).strip() for name in header],
            rows=_xlsx_rows(rows),
            rows_expected=max(max_row - 1, 0) if max_row else None,
        )
    finally:
        # In read-only mode the workbook keeps the file open until it's closed.
        workbook.close()


_NOT_AN_XLSX = (
    "The file couldn't be read as an Excel workbook (.xlsx). Open it in Excel, save it as .xlsx "
    "again, and choose it again."
)


def _check_unpacked_size(file: BinaryIO) -> None:
    try:
        with zipfile.ZipFile(file) as archive:
            unpacked = sum(entry.file_size for entry in archive.infolist())
    except zipfile.BadZipFile:
        raise FileProblem(_NOT_AN_XLSX) from None
    finally:
        file.seek(0)
    if unpacked > MAX_UNPACKED_XLSX_SIZE:
        raise FileProblem("The workbook is too large once unpacked. Save it as a .csv file instead.")


def _xlsx_rows(rows) -> Iterator[tuple[int, tuple[Any, ...]]]:
    # In read-only mode openpyxl gives an empty row for each row missing from the file, so the
    # numbers stay in step with the spreadsheet's.
    for number, cells in enumerate(rows, start=2):
        if not _is_empty(cells):
            yield number, cells
