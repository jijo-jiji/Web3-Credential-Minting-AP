"""Record import (UC004): REQ_F201 to REQ_F203, REQ_F205, REQ_F206 and the access rules (REQ_NF04).

The STP's steps for TC004.1 to TC004.3 aren't in the repo, so these tests follow our reading of
the requirements:
- TC004.1 (REQ_F201): a valid .csv or .xlsx file is saved as readings, Pending Seal.
- TC004.2 (REQ_F202): bad rows are rejected, each with its reason, and the good rows are saved.
- TC004.3 (REQ_F203): a reading already saved for the same logger and time is skipped.
"""

import csv
import io
import shutil
import tempfile
import threading
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from openpyxl import Workbook

from coldchain import record_import
from coldchain.dates import malaysia_time, malaysia_today
from coldchain.demo import COLDLINK, MEDICHILL, create_demo_data
from coldchain.fingerprints import fingerprint_matches
from coldchain.models import Company, DataLogger, Product, Record, RecordImport
from coldchain.record_import import FAILED_MESSAGE, STALLED_MESSAGE, _BatchSaver

URL = "/api/v1/records/imports/"
HEADER = ["logger_id", "product_code", "location", "timestamp", "temperature_c"]
APRIL_1 = date(2027, 4, 1)

# Readings of a logger the demo data doesn't have, so they never clash with it.
LOGGER = "TRIX8-0100"
GOOD_ROWS = [
    [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "4.5"],
    [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:10", "4.6"],
    [LOGGER, "INS-01", "Cold Room C", "2027-04-01 08:20", "-0.5"],
]

TIMESTAMP_HELP = "Use YYYY-MM-DD HH:mm or DD/MM/YYYY HH:mm, for example 2027-03-02 17:20."
NUMBER_HELP = "Use a point for decimals, for example 4.5."

# Uploaded files go to a temporary folder, not the repo's media folder.
TEST_MEDIA = tempfile.mkdtemp(prefix="immutal-test-media-")


def tearDownModule():
    shutil.rmtree(TEST_MEDIA, ignore_errors=True)


def csv_upload(rows, header=HEADER, name="readings.csv"):
    text = StringIO()
    writer = csv.writer(text)
    writer.writerow(header)
    writer.writerows(rows)
    return SimpleUploadedFile(name, text.getvalue().encode("utf-8"), content_type="text/csv")


def xlsx_upload(rows, header=HEADER, name="readings.xlsx"):
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(header)
    for row in rows:
        sheet.append(row)
    data = io.BytesIO()
    workbook.save(data)
    return SimpleUploadedFile(name, data.getvalue())


@override_settings(RUN_JOBS_IN_BACKGROUND=False, MEDIA_ROOT=TEST_MEDIA)
class ImportTestCase(TestCase):
    """Imports run straight away here, not in a background thread."""

    @classmethod
    def setUpTestData(cls):
        create_demo_data(password="test-password")
        users = get_user_model().objects
        cls.operator = users.get(username="coldlink.operator")
        cls.qa_officer = users.get(username="coldlink.qa")
        cls.medichill_operator = users.get(username="medichill.operator")
        cls.coldlink = Company.objects.get(name=COLDLINK)
        cls.medichill = Company.objects.get(name=MEDICHILL)

    def setUp(self):
        self.client.force_login(self.operator)

    def upload(self, file):
        return self.client.post(URL, {"file": file})

    def import_file(self, file):
        """Uploads a file and starts its import, which ends before the answer comes back."""
        uploaded = self.upload(file)
        self.assertEqual(uploaded.status_code, 201, uploaded.content)
        started = self.client.post(f"{URL}{uploaded.json()['id']}/start/")
        self.assertEqual(started.status_code, 202, started.content)
        return started.json()

    def rejected(self, import_id, page=1):
        response = self.client.get(f"{URL}{import_id}/rejected-rows/", {"page": page})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def readings_of(self, logger_code, company=None):
        return Record.objects.filter(
            company=company or self.coldlink, logger__code=logger_code
        ).order_by("recorded_at")


class ImportValidFileTests(ImportTestCase):
    """TC004.1 (REQ_F201): a valid file is saved as readings, Pending Seal."""

    def test_csv_file_is_previewed_then_saved_pending_seal(self):
        records_before = Record.objects.count()

        uploaded = self.upload(csv_upload(GOOD_ROWS))
        self.assertEqual(uploaded.status_code, 201)
        data = uploaded.json()
        self.assertEqual(data["status"], "Ready")
        self.assertEqual(data["file_name"], "readings.csv")
        self.assertEqual(data["uploaded_by"], "Aiman")
        self.assertEqual(data["rows_expected"], 3)
        self.assertEqual(data["ignored_columns"], [])
        self.assertEqual(
            data["preview"],
            [{"row": n, "values": dict(zip(HEADER, row)), "problem": ""} for n, row in enumerate(GOOD_ROWS, start=2)],
        )
        # Nothing is saved until the operator starts the import.
        self.assertEqual(Record.objects.count(), records_before)

        started = self.client.post(f"{URL}{data['id']}/start/")
        self.assertEqual(started.status_code, 202)
        result = started.json()
        self.assertEqual(result["status"], "Done")
        self.assertEqual(
            (result["rows_done"], result["saved"], result["duplicates"], result["rejected"]), (3, 3, 0, 0)
        )
        self.assertEqual(result["error"], "")
        self.assertTrue(result["finished_at"].endswith("+08:00"))

        readings = self.readings_of(LOGGER)
        self.assertEqual(
            [(r.recorded_at, r.product.code, r.temperature_c, r.location) for r in readings],
            [
                (malaysia_time(APRIL_1, 8, 0), "HBV-01", Decimal("4.50"), "Cold Room C"),
                (malaysia_time(APRIL_1, 8, 10), "HBV-01", Decimal("4.60"), "Cold Room C"),
                (malaysia_time(APRIL_1, 8, 20), "INS-01", Decimal("-0.50"), "Cold Room C"),
            ],
        )
        for reading in readings:
            self.assertEqual(reading.record_type, Record.Type.READING)
            self.assertEqual(reading.status, Record.Status.PENDING_SEAL)
            self.assertIsNone(reading.seal)
        # The uploaded file is only kept until the import ends.
        self.assertFalse(RecordImport.objects.get(pk=data["id"]).file)

    def test_xlsx_file_is_saved(self):
        rows = [
            [1000820981, "HBV-01", "Vaccine carrier", datetime(2027, 4, 1, 8, 0), 4.5],
            [],  # An empty row is skipped, and the next rows keep their numbers.
            [1000820981, "HBV-01", "Vaccine carrier", datetime(2027, 4, 1, 8, 10), 5],
            [1000820981, "HBV-01", "Vaccine carrier", "01/04/2027 08:20", "5.1"],
            [1000820981, "HBV-01", "Vaccine carrier", time(8, 30), 5.2],
        ]
        uploaded = self.upload(xlsx_upload(rows))
        self.assertEqual(uploaded.status_code, 201)
        preview = uploaded.json()["preview"]
        self.assertEqual([row["row"] for row in preview], [2, 4, 5, 6])
        # Excel cells show as the spreadsheet would show them.
        self.assertEqual(
            preview[0]["values"],
            {
                "logger_id": "1000820981",
                "product_code": "HBV-01",
                "location": "Vaccine carrier",
                "timestamp": "2027-04-01 08:00:00",
                "temperature_c": "4.5",
            },
        )
        self.assertEqual(preview[3]["problem"], "timestamp has a time but no date.")

        result = self.client.post(f"{URL}{uploaded.json()['id']}/start/").json()
        self.assertEqual((result["status"], result["saved"], result["rejected"]), ("Done", 3, 1))
        self.assertEqual(
            [(r.recorded_at, r.temperature_c) for r in self.readings_of("1000820981")],
            [
                (malaysia_time(APRIL_1, 8, 0), Decimal("4.50")),
                (malaysia_time(APRIL_1, 8, 10), Decimal("5.00")),
                (malaysia_time(APRIL_1, 8, 20), Decimal("5.10")),
            ],
        )
        self.assertEqual(self.rejected(result["id"])["results"][0]["row"], 6)

    def test_dashboard_counts_the_imported_readings(self):
        today = {"date": malaysia_today().isoformat()}
        before = self.client.get("/api/v1/dashboard/summary/", today).json()
        self.import_file(csv_upload(GOOD_ROWS))
        after = self.client.get("/api/v1/dashboard/summary/", today).json()
        self.assertEqual(after["records_imported_today"], before["records_imported_today"] + 3)
        self.assertEqual(after["records_pending_seal"], before["records_pending_seal"] + 3)

    def test_a_new_logger_is_added_and_a_known_one_is_used(self):
        self.import_file(
            csv_upload(
                [
                    ["TRIX8-0001", "HBV-01", "Cold Room A", "2027-04-01 08:00", "4.5"],
                    ["VAN7-0001", "HBV-01", "Delivery van 7", "2027-04-01 08:00", "6.0"],
                    ["VAN7-0001", "HBV-01", "Klinik Sejahtera Setapak", "2027-04-01 09:00", "6.5"],
                ]
            )
        )
        self.assertEqual(DataLogger.objects.filter(company=self.coldlink, code="TRIX8-0001").count(), 1)
        self.assertEqual(self.readings_of("TRIX8-0001").filter(recorded_at=malaysia_time(APRIL_1, 8)).count(), 1)
        van = DataLogger.objects.get(company=self.coldlink, code="VAN7-0001")
        self.assertEqual(van.location, "Delivery van 7")  # The location of its first row
        self.assertEqual([r.location for r in self.readings_of("VAN7-0001")], ["Delivery van 7", "Klinik Sejahtera Setapak"])

    def test_column_names_ignore_case_spaces_order_and_extra_columns(self):
        header = [" Temperature_C", "note", "TIMESTAMP", "Location ", "product_code", "Logger_ID"]
        result = self.import_file(
            csv_upload([["4.5", "checked", "2027-04-01 08:00", "Cold Room C", "HBV-01", LOGGER]], header=header)
        )
        self.assertEqual(result["ignored_columns"], ["note"])
        self.assertEqual(result["saved"], 1)
        self.assertEqual(self.readings_of(LOGGER).get().temperature_c, Decimal("4.50"))

    def test_excel_csv_files_with_semicolons_or_windows_text_or_a_byte_order_mark(self):
        semicolons = (
            "logger_id;product_code;location;timestamp;temperature_c\r\n"
            "TRIX8-0100;HBV-01;Bilik sejuk °2;2027-04-01 08:00;4.5\r\n"
        )
        self.assertEqual(self.import_file(SimpleUploadedFile("excel.csv", semicolons.encode("cp1252")))["saved"], 1)
        self.assertEqual(self.readings_of(LOGGER).get().location, "Bilik sejuk °2")

        with_bom = "﻿logger_id,product_code,location,timestamp,temperature_c\nTRIX8-0101,HBV-01,Cold Room C,2027-04-01 08:00,4.5\n"
        self.assertEqual(self.import_file(SimpleUploadedFile("utf8.csv", with_bom.encode("utf-8")))["saved"], 1)

    def test_only_csv_and_xlsx_files_of_up_to_20_mb(self):
        limit = 20 * 1024 * 1024
        cases = [
            (SimpleUploadedFile("readings.txt", b"logger_id"), "Choose a .csv or .xlsx file."),
            (
                SimpleUploadedFile("readings.xls", b"\xd0\xcf\x11\xe0"),
                "Old Excel files (.xls) can't be read. In Excel, save the file as .xlsx or .csv, "
                "then choose it again.",
            ),
            (SimpleUploadedFile("readings.csv", b""), "The file is empty."),
            (
                SimpleUploadedFile("readings.xlsx", b"not really a workbook"),
                "The file couldn't be read as an Excel workbook (.xlsx). Open it in Excel, save it as "
                ".xlsx again, and choose it again.",
            ),
            (
                SimpleUploadedFile("big.csv", b"a,b\n" * (limit // 4) + b"a"),
                "The file is 20.1 MB, over the 20 MB limit. Split it into smaller files.",
            ),
        ]
        for file, message in cases:
            with self.subTest(file.name):
                response = self.upload(file)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json(), {"file": [message]})
        # A file of exactly 20 MB gets past the size check (and then fails on its columns).
        response = self.upload(SimpleUploadedFile("twenty.csv", b"a,b\n" * (limit // 4)))
        self.assertIn("must name the columns", response.json()["file"][0])
        self.assertEqual(self.client.post(URL, {}).json(), {"file": ["Choose a .csv or .xlsx file."]})
        self.assertFalse(RecordImport.objects.exists())

    def test_a_workbook_too_large_once_unpacked_is_refused(self):
        with mock.patch("coldchain.spreadsheets.MAX_UNPACKED_XLSX_SIZE", 1000):
            response = self.upload(xlsx_upload(GOOD_ROWS))
        self.assertEqual(
            response.json(), {"file": ["The workbook is too large once unpacked. Save it as a .csv file instead."]}
        )


    def test_an_imported_record_is_saved_the_same_as_django_would_save_it(self):
        # REQ_NF02: the import writes its own INSERT for speed (_insert_all). Each column must
        # come back exactly as a record saved through Django's ORM does.
        before = timezone.now()
        self.import_file(csv_upload([[LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "4.5"]]))
        imported = self.readings_of(LOGGER).get()
        product = Product.objects.get(company=self.coldlink, code="HBV-01")
        by_django = Record.objects.create(
            company=self.coldlink,
            product=product,
            logger=imported.logger,
            recorded_at=malaysia_time(date(2027, 4, 1), 9, 0),
            temperature_c=Decimal("4.5"),
            location="Cold Room C",
        )
        by_django.refresh_from_db()

        columns = ["company_id", "product_id", "logger_id", "record_type", "location",
                   "seal_id", "merkle_proof", "status"]
        self.assertEqual(
            {c: getattr(imported, c) for c in columns}, {c: getattr(by_django, c) for c in columns}
        )
        # REQ_F205: the import fingerprints each record (UC006); the ORM alone doesn't.
        self.assertEqual(len(imported.salt), 32)
        self.assertTrue(fingerprint_matches(imported))
        self.assertEqual(imported.status, "Pending Seal")
        self.assertEqual(imported.recorded_at, malaysia_time(date(2027, 4, 1), 8, 0))
        self.assertEqual(imported.temperature_c, Decimal("4.50"))
        self.assertTrue(before <= imported.created_at <= timezone.now())


class ImportBadRowsTests(ImportTestCase):
    """TC004.2 (REQ_F202): bad rows are rejected, each with its reason, and good rows are saved."""

    def test_bad_rows_are_rejected_with_their_reasons_and_good_rows_saved(self):
        rows = [
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "4.5"],  # row 2: good
            ["", "HBV-01", "Cold Room C", "2027-04-01 08:10", "4.6"],
            [LOGGER, "XYZ-99", "Cold Room C", "2027-04-01 08:20", "4.6"],
            [LOGGER, "HBV-01", "", "2027-04-01 08:30", "4.6"],
            [LOGGER, "HBV-01", "Cold Room C", "yesterday", "4.6"],
            [LOGGER, "HBV-01", "Cold Room C", "31/02/2027 08:50", "4.6"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 09:00", "abc"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 09:10", "4,6"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 09:20", "150"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 09:30", "4.567"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 09:40", ""],
            ["", "", "", "", ""],  # row 13: an empty row is skipped, not rejected
            [LOGGER, "INS-01", "Cold Room C", "02/04/2027 10:00", "5"],  # row 14: good
            ["", "XYZ-99", "Cold Room C", "soon", "hot"],
            [LOGGER, "HBV-01", "C" * 201, "2027-04-01 10:10", "4.5"],
        ]
        result = self.import_file(csv_upload(rows))
        self.assertEqual(
            (result["status"], result["rows_done"], result["saved"], result["duplicates"], result["rejected"]),
            ("Done", 14, 2, 0, 12),
        )

        rejected = self.rejected(result["id"])
        self.assertEqual(rejected["count"], 12)
        self.assertEqual(
            [(row["row"], row["reason"]) for row in rejected["results"]],
            [
                (3, "logger_id is empty."),
                (4, 'Your company has no product with the code "XYZ-99".'),
                (5, "location is empty."),
                (6, f'timestamp "yesterday" isn\'t a date and time. {TIMESTAMP_HELP}'),
                (7, f'timestamp "31/02/2027 08:50" isn\'t a date and time. {TIMESTAMP_HELP}'),
                (8, f'temperature_c "abc" isn\'t a number. {NUMBER_HELP}'),
                (9, f'temperature_c "4,6" isn\'t a number. {NUMBER_HELP}'),
                (10, "temperature_c 150 is outside -100 to 100 °C."),
                (11, "temperature_c 4.567 has more than 2 decimal places."),
                (12, "temperature_c is empty."),
                (
                    15,
                    'logger_id is empty. Your company has no product with the code "XYZ-99". '
                    f'timestamp "soon" isn\'t a date and time. {TIMESTAMP_HELP} '
                    f'temperature_c "hot" isn\'t a number. {NUMBER_HELP}',
                ),
                (16, "location is longer than 200 characters."),
            ],
        )
        self.assertEqual(rejected["results"][0]["values"], dict(zip(HEADER, rows[1])))
        self.assertEqual(
            [(r.recorded_at, r.temperature_c) for r in self.readings_of(LOGGER)],
            [(malaysia_time(APRIL_1, 8, 0), Decimal("4.50")), (malaysia_time(date(2027, 4, 2), 10, 0), Decimal("5.00"))],
        )

    def test_rejected_rows_download_lists_every_rejected_row(self):
        rows = [
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "150"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:10", "4.5"],
            [LOGGER, "XYZ-99", "Cold Room C", "2027-04-01 08:20", "4.5"],
        ]
        result = self.import_file(csv_upload(rows, name="cold room c.csv"))
        response = self.client.get(f"{URL}{result['id']}/rejected-rows.csv")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(response["Content-Disposition"], 'attachment; filename="cold room c rejected rows.csv"')
        content = b"".join(response.streaming_content).decode("utf-8")
        # The byte order mark makes Excel read the file as UTF-8.
        self.assertTrue(content.startswith("﻿"))
        self.assertEqual(
            list(csv.reader(StringIO(content[1:]))),
            [
                ["row", "reason", *HEADER],
                ["2", "temperature_c 150 is outside -100 to 100 °C.", *rows[0]],
                ["4", 'Your company has no product with the code "XYZ-99".', *rows[2]],
            ],
        )

        # Once fixed, the downloaded file imports as it is: its row and reason columns are ignored.
        fixed = content[1:].replace(",150", ",5.0").replace("XYZ-99", "INS-01")
        result = self.import_file(SimpleUploadedFile("fixed.csv", fixed.encode("utf-8")))
        self.assertEqual(result["ignored_columns"], ["row", "reason"])
        self.assertEqual((result["saved"], result["rejected"]), (2, 0))

    def test_rejected_rows_come_25_to_a_page(self):
        rows = [[LOGGER, "XYZ-99", "Cold Room C", f"2027-04-01 08:{minute:02d}", "4.5"] for minute in range(30)]
        result = self.import_file(csv_upload(rows))
        first, second, third = self.rejected(result["id"], 1), self.rejected(result["id"], 2), self.rejected(result["id"], 3)
        self.assertEqual((first["count"], first["page"], first["page_size"]), (30, 1, 25))
        self.assertEqual([row["row"] for row in first["results"]], list(range(2, 27)))
        self.assertEqual([row["row"] for row in second["results"]], list(range(27, 32)))
        self.assertEqual(third["results"], [])
        response = self.client.get(f"{URL}{result['id']}/rejected-rows/", {"page": "first"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"page": ["Enter a page number: 1, 2, 3 and so on."]})

    def test_preview_shows_the_first_10_rows_and_their_problems(self):
        rows = [[LOGGER, "HBV-01", "Cold Room C", f"2027-04-01 08:{minute:02d}", "4.5"] for minute in range(12)]
        rows[1][4] = "abc"
        data = self.upload(csv_upload(rows)).json()
        self.assertEqual([row["row"] for row in data["preview"]], list(range(2, 12)))
        self.assertEqual(data["preview"][0]["problem"], "")
        self.assertEqual(data["preview"][1]["problem"], f'temperature_c "abc" isn\'t a number. {NUMBER_HELP}')
        self.assertEqual(data["rows_expected"], 12)

    def test_a_file_without_the_required_columns_is_refused(self):
        header = ["Index", "Date", "Time", "Readings (°C)", "Type"]
        response = self.upload(csv_upload([["1", "5/13/2018", "10:47:45 AM", "30.1", ""]], header=header))
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(),
            {
                "file": [
                    "The file's first row must name the columns logger_id, product_code, location, "
                    "timestamp and temperature_c. It has no logger_id, product_code, location, timestamp "
                    "and temperature_c columns. Its first row has: Index, Date, Time, Readings (°C), Type."
                ]
            },
        )
        response = self.upload(csv_upload(GOOD_ROWS, header=["logger_id", "product_code", "Location", "time", "temp"]))
        self.assertIn("It has no timestamp and temperature_c columns.", response.json()["file"][0])
        self.assertFalse(RecordImport.objects.exists())

    def test_files_with_no_readings_or_two_columns_of_a_name_are_refused(self):
        cases = [
            (csv_upload([]), "The file has column names but no rows of readings."),
            (
                csv_upload([[LOGGER, LOGGER, "HBV-01", "C", "2027-04-01 08:00", "4.5"]], header=["logger_id", *HEADER]),
                "The file has two logger_id columns. Keep one, then choose the file again.",
            ),
            (SimpleUploadedFile("blank.csv", b"\r\n\r\n"), "The file's first row is empty. It must name the columns."),
        ]
        for file, message in cases:
            with self.subTest(message):
                self.assertEqual(self.upload(file).json(), {"file": [message]})


class ImportDuplicateTests(ImportTestCase):
    """TC004.3 (REQ_F203): a reading already saved for the same logger and time is skipped."""

    def test_importing_the_same_file_again_saves_nothing(self):
        first = self.import_file(csv_upload(GOOD_ROWS))
        self.assertEqual(first["saved"], 3)
        records = Record.objects.count()

        second = self.import_file(csv_upload(GOOD_ROWS))
        self.assertEqual(
            (second["status"], second["saved"], second["duplicates"], second["rejected"]), ("Done", 0, 3, 0)
        )
        self.assertEqual(Record.objects.count(), records)

    def test_a_saved_reading_is_never_changed_by_a_later_import(self):
        # REQ_F206: the demo data's 17:20 reading in Cold Room A on 02/03/2027 stays as it is.
        saved = Record.objects.get(logger__code="TRIX8-0001", recorded_at=malaysia_time(date(2027, 3, 2), 17, 20))
        temperature = saved.temperature_c
        result = self.import_file(csv_upload([["TRIX8-0001", "HBV-01", "Cold Room A", "02/03/2027 17:20", "9.9"]]))
        self.assertEqual((result["saved"], result["duplicates"]), (0, 1))
        saved.refresh_from_db()
        self.assertEqual(saved.temperature_c, temperature)

    def test_the_same_reading_twice_in_one_file_is_saved_once(self):
        rows = [
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "4.5"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "4.7"],
            # The same moment in UTC: 00:00 UTC is 08:00 in Malaysia.
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01T00:00:00Z", "4.9"],
        ]
        result = self.import_file(csv_upload(rows))
        self.assertEqual((result["saved"], result["duplicates"]), (1, 2))
        self.assertEqual(self.readings_of(LOGGER).get().temperature_c, Decimal("4.50"))  # The first one

    def test_duplicates_are_found_across_batches(self):
        times = ["08:00", "08:10", "08:20", "08:00", "08:30"]
        rows = [[LOGGER, "HBV-01", "Cold Room C", f"2027-04-01 {t}", "4.5"] for t in times]
        with mock.patch("coldchain.record_import.BATCH_SIZE", 2):
            result = self.import_file(csv_upload(rows))
        self.assertEqual((result["rows_done"], result["saved"], result["duplicates"]), (5, 4, 1))

    def test_the_same_time_on_another_logger_or_company_is_not_a_duplicate(self):
        rows = [
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "4.5"],
            ["TRIX8-0101", "HBV-01", "Cold Room D", "2027-04-01 08:00", "4.5"],
        ]
        self.assertEqual(self.import_file(csv_upload(rows))["saved"], 2)

        # MediChill's own logger with the same ID, at the same time, is MediChill's reading.
        Product.objects.create(company=self.medichill, code="HBV-01", name="Hepatitis B vaccine")
        self.client.force_login(self.medichill_operator)
        result = self.import_file(csv_upload([[LOGGER, "HBV-01", "Store 1", "2027-04-01 08:00", "4.5"]]))
        self.assertEqual((result["saved"], result["duplicates"]), (1, 0))
        self.assertEqual(self.readings_of(LOGGER, self.medichill).get().logger.company, self.medichill)

    def test_readings_saved_by_someone_else_meanwhile_are_skipped(self):
        # Another import saves the 08:10 reading between this import's check and its save. The
        # database's unique constraint stops it being saved twice.
        check_for_duplicates = _BatchSaver._new_records

        def check_then_someone_else_saves(saver, readings):
            records, duplicates = check_for_duplicates(saver, readings)
            Record.objects.create(
                company=self.coldlink,
                product=records[1].product,
                logger=records[1].logger,
                recorded_at=records[1].recorded_at,
                temperature_c=Decimal("7.0"),
            )
            return records, duplicates

        with mock.patch.object(_BatchSaver, "_new_records", check_then_someone_else_saves):
            result = self.import_file(csv_upload(GOOD_ROWS))
        self.assertEqual((result["saved"], result["duplicates"]), (2, 1))
        self.assertEqual(
            [r.temperature_c for r in self.readings_of(LOGGER)], [Decimal("4.50"), Decimal("7.00"), Decimal("-0.50")]
        )


class ImportTimeTests(ImportTestCase):
    def test_times_without_an_offset_are_malaysia_time(self):
        rows = [
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01 08:00", "4.5"],
            [LOGGER, "HBV-01", "Cold Room C", "01/04/2027 08:10", "4.5"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01T08:20:30+08:00", "4.5"],
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01T06:15+05:45", "4.5"],  # Nepal time
            [LOGGER, "HBV-01", "Cold Room C", "2027-04-01T00:40:00Z", "4.5"],  # UTC
        ]
        self.assertEqual(self.import_file(csv_upload(rows))["saved"], 5)
        self.assertEqual(
            [r.recorded_at for r in self.readings_of(LOGGER)],
            [
                malaysia_time(APRIL_1, 8, 0),
                malaysia_time(APRIL_1, 8, 10),
                malaysia_time(APRIL_1, 8, 20) + timedelta(seconds=30),
                malaysia_time(APRIL_1, 8, 30),
                malaysia_time(APRIL_1, 8, 40),
            ],
        )


class ImportAccessTests(ImportTestCase):
    """REQ_NF04: operators only, and only their own company's imports and products."""

    def test_other_roles_cannot_import(self):
        self.client.force_login(self.qa_officer)
        response = self.upload(csv_upload(GOOD_ROWS))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json(), {"detail": "Only operators can import records."})

    def test_users_without_a_company_and_visitors_cannot_import(self):
        self.client.force_login(get_user_model().objects.create_superuser("admin", password="test-password"))
        self.assertEqual(self.upload(csv_upload(GOOD_ROWS)).status_code, 403)
        self.client.logout()
        self.assertEqual(self.upload(csv_upload(GOOD_ROWS)).status_code, 403)
        self.assertFalse(RecordImport.objects.exists())

    def test_an_operator_never_reaches_another_companys_import(self):
        coldlink_import = self.upload(csv_upload(GOOD_ROWS)).json()["id"]
        self.client.force_login(self.medichill_operator)
        base = f"{URL}{coldlink_import}/"
        for method, path in [
            ("get", base),
            ("post", f"{base}start/"),
            ("delete", base),
            ("get", f"{base}rejected-rows/"),
            ("get", f"{base}rejected-rows.csv"),
        ]:
            with self.subTest(f"{method} {path}"):
                self.assertEqual(getattr(self.client, method)(path).status_code, 404)
        self.assertEqual(RecordImport.objects.get(pk=coldlink_import).status, "Ready")
        self.assertFalse(self.readings_of(LOGGER).exists())

    def test_another_companys_products_are_unknown(self):
        self.client.force_login(self.medichill_operator)
        result = self.import_file(csv_upload(GOOD_ROWS[:1]))
        self.assertEqual((result["saved"], result["rejected"]), (0, 1))
        self.assertEqual(
            self.rejected(result["id"])["results"][0]["reason"], 'Your company has no product with the code "HBV-01".'
        )


class ImportLifecycleTests(ImportTestCase):
    def test_an_import_starts_only_once(self):
        import_id = self.upload(csv_upload(GOOD_ROWS)).json()["id"]
        self.assertEqual(self.client.post(f"{URL}{import_id}/start/").status_code, 202)
        again = self.client.post(f"{URL}{import_id}/start/")
        self.assertEqual(again.status_code, 409)
        self.assertEqual(again.json(), {"detail": "This import has already started."})
        self.assertEqual(self.readings_of(LOGGER).count(), 3)

    def test_an_import_that_has_not_started_can_be_removed(self):
        import_id = self.upload(csv_upload(GOOD_ROWS)).json()["id"]
        stored_file = Path(RecordImport.objects.get(pk=import_id).file.path)
        self.assertTrue(stored_file.exists())
        self.assertEqual(self.client.delete(f"{URL}{import_id}/").status_code, 204)
        self.assertFalse(RecordImport.objects.filter(pk=import_id).exists())
        self.assertFalse(stored_file.exists())

    def test_a_started_import_and_its_readings_stay(self):
        # REQ_F206: saved readings are never deleted.
        import_id = self.import_file(csv_upload(GOOD_ROWS))["id"]
        response = self.client.delete(f"{URL}{import_id}/")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            response.json(),
            {"detail": "This import has started, so it can't be removed. Its readings are saved for good."},
        )
        self.assertTrue(RecordImport.objects.filter(pk=import_id).exists())
        self.assertEqual(self.readings_of(LOGGER).count(), 3)

    def test_every_new_record_goes_through_the_fingerprint_hook(self):
        # REQ_F205: the hook sees each new reading once, before it is saved.
        seen = []
        with mock.patch(
            "coldchain.record_import.give_fingerprints",
            side_effect=lambda records: seen.extend((r.pk, r.recorded_at) for r in records),
        ):
            self.import_file(csv_upload([*GOOD_ROWS, GOOD_ROWS[0]]))
        self.assertEqual(
            seen, [(None, malaysia_time(APRIL_1, 8, minute)) for minute in (0, 10, 20)]
        )

    def test_an_import_that_stopped_moving_is_marked_failed(self):
        import_id = self.upload(csv_upload(GOOD_ROWS)).json()["id"]
        RecordImport.objects.filter(pk=import_id).update(
            status="Importing", updated_at=timezone.now() - timedelta(minutes=4)
        )
        self.assertEqual(self.client.get(f"{URL}{import_id}/").json()["status"], "Importing")

        RecordImport.objects.filter(pk=import_id).update(updated_at=timezone.now() - timedelta(minutes=6))
        result = self.client.get(f"{URL}{import_id}/").json()
        self.assertEqual((result["status"], result["error"]), ("Failed", STALLED_MESSAGE))
        self.assertFalse(RecordImport.objects.get(pk=import_id).file)

    def test_a_server_error_during_an_import_is_reported(self):
        with (
            mock.patch("coldchain.record_import._insert", side_effect=RuntimeError("Disk full")),
            self.assertLogs("coldchain.record_import", "ERROR"),
        ):
            result = self.import_file(csv_upload(GOOD_ROWS))
        self.assertEqual((result["status"], result["error"]), ("Failed", FAILED_MESSAGE))
        self.assertFalse(RecordImport.objects.get(pk=result["id"]).file)


class ConvertNepalFileTests(ImportTestCase):
    def test_a_nepal_logger_file_becomes_an_import_file(self):
        folder = Path(tempfile.mkdtemp(prefix="immutal-nepal-"))
        self.addCleanup(shutil.rmtree, folder, True)
        # Made-up readings in the dataset's LogTag format, in Windows-1252 text like the real files.
        source = folder / "1000820981DHADAO3LS Started 5-13-2018, Finished 5-23-2018.csv"
        source.write_bytes(
            (
                "Index,Date,Time,Readings (°C),Type\r\n"
                '1,"5/13/2018","10:47:45 AM","25.4",\r\n'
                '2,"5/13/2018","10:57:45 PM","4.0","Download Mark"\r\n'
                '3,"5/13/2018","11:07:45 PM","",\r\n'
            ).encode("cp1252")
        )
        call_command("convert_nepal_file", str(source), stdout=StringIO())

        target = folder / "1000820981DHADAO3LS Started 5-13-2018, Finished 5-23-2018 import.csv"
        place = "Vaccine carrier, Nepal health post"
        self.assertEqual(
            list(csv.reader(target.read_text(encoding="utf-8").splitlines())),
            [
                HEADER,
                ["1000820981", "HBV-01", place, "2018-05-13T10:47:45+05:45", "25.4"],
                ["1000820981", "HBV-01", place, "2018-05-13T22:57:45+05:45", "4.0"],
                ["1000820981", "HBV-01", place, "2018-05-13T23:07:45+05:45", ""],
            ],
        )

        # The record import takes it. The row without a reading is rejected, with its reason.
        result = self.import_file(SimpleUploadedFile(target.name, target.read_bytes()))
        self.assertEqual((result["saved"], result["rejected"]), (2, 1))
        # 10:47:45 in Nepal (+05:45) is 13:02:45 in Malaysia (+08:00).
        self.assertEqual(
            self.readings_of("1000820981").first().recorded_at,
            malaysia_time(date(2018, 5, 13), 13, 2) + timedelta(seconds=45),
        )


@override_settings(RUN_JOBS_IN_BACKGROUND=True, MEDIA_ROOT=TEST_MEDIA)
class BackgroundImportTests(TransactionTestCase):
    """REQ_NF02: the start request answers at once, and the import runs in a thread."""

    def test_the_import_runs_after_the_request_has_answered(self):
        create_demo_data(password="test-password")
        self.client.force_login(get_user_model().objects.get(username="coldlink.operator"))
        import_id = self.client.post(URL, {"file": csv_upload(GOOD_ROWS)}).json()["id"]

        # Hold the import back until the start request has answered.
        go = threading.Event()
        run_import = record_import.run_import

        def run_when_told(pk):
            go.wait(timeout=10)
            run_import(pk)

        with mock.patch("coldchain.record_import.run_import", run_when_told):
            started = self.client.post(f"{URL}{import_id}/start/")
            self.assertEqual(started.status_code, 202)
            self.assertEqual(started.json()["status"], "Importing")
            go.set()
            for thread in threading.enumerate():
                if thread.name == f"immutal-import-{import_id}":
                    thread.join(timeout=30)

        result = self.client.get(f"{URL}{import_id}/").json()
        self.assertEqual((result["status"], result["saved"]), ("Done", 3))
