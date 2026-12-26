"""Immutal's data model (SRS Appendix B).

Only the models the operator dashboard (UC022) and record import (UC004) need exist so far.
The other SRS entities (ReceiverOrganisation, TemperatureRule, ExcursionCase, CorrectiveAction,
Shipment, Handover, DeliveryConfirmation, Alert and AuditLog) come with their own modules.
RecordImport and ImportRejectedRow aren't SRS entities: they keep track of one imported file.
"""

import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class Company(models.Model):
    """A cold-chain company and its workspace. Users only see their own company's data (REQ_NF04)."""

    name = models.CharField(max_length=200, unique=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"

    def __str__(self) -> str:
        return self.name


class UserProfile(models.Model):
    """The company and role of a user (UC001 to UC003).

    Django's built-in User keeps the login details, and this profile adds the company and role.
    Together they are the SRS "User" entity. Switching AUTH_USER_MODEL instead would force a
    database reset.
    """

    class Role(models.TextChoices):
        # The same keys as frontend/lib/nav.ts
        COMPANY_ADMIN = "company_admin", "Company Admin"
        OPERATOR = "operator", "Operator"
        QA_OFFICER = "qa_officer", "QA Officer"
        RECEIVER = "receiver", "Receiver"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile"
    )
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="members")
    role = models.CharField(max_length=20, choices=Role.choices)

    def __str__(self) -> str:
        return f"{self.user} ({self.get_role_display()}, {self.company})"


class Product(models.Model):
    """Something the company stores or ships, such as a vaccine.

    Its allowed temperature range lives in TemperatureRule, which comes with UC013.
    """

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="products")
    code = models.CharField(max_length=40, help_text="For example HBV-01. Unique within the company.")
    name = models.CharField(max_length=200)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["company", "code"], name="unique_product_code_per_company"),
        ]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class DataLogger(models.Model):
    """A temperature logger in a cold room or a truck."""

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="loggers")
    code = models.CharField(
        max_length=60,
        help_text="The logger's ID as imported files give it (the logger_id column), "
        "usually its serial number. Unique within the company.",
    )
    device_model = models.CharField(max_length=100, blank=True, help_text="For example LogTag TRIX-8.")
    location = models.CharField(max_length=200, blank=True, help_text="Where it is, for example Cold Room A.")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(fields=["company", "code"], name="unique_logger_code_per_company"),
        ]

    def __str__(self) -> str:
        return self.code


class Seal(models.Model):
    """One day's seal: the Merkle root of every record saved on one Malaysia date, from all
    companies, sent to the sealing contract in one transaction (UC008, REQ_NF12).

    Azizi's daily seal creates and updates these. The dashboard only reads them.
    """

    class Status(models.TextChoices):
        # Pending until the transaction is confirmed. Failed after 3 retries 10 minutes apart,
        # and its records then move to the next seal. No records: nothing was saved that day.
        PENDING = "Pending", "Pending"
        CONFIRMED = "Confirmed", "Confirmed"
        FAILED = "Failed", "Failed"
        NO_RECORDS = "No records", "No records"

    seal_date = models.DateField(
        unique=True,
        help_text="The Malaysia date of the records in this seal. "
        "On the contract it is the day number YYYYMMDD.",
    )
    merkle_root = models.CharField(max_length=66, blank=True, help_text="Hex, 0x and 64 digits.")
    record_count = models.PositiveIntegerField(default=0, help_text="All companies' records in this seal.")
    tx_hash = models.CharField(max_length=66, blank=True, help_text="Hex, 0x and 64 digits.")
    block_no = models.PositiveBigIntegerField(null=True, blank=True)
    contract_address = models.CharField(max_length=42, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    # REQ_F303: tries in the latest run (the first and up to 3 retries), and why the last failed.
    attempts = models.PositiveSmallIntegerField(default=0)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-seal_date"]

    def __str__(self) -> str:
        return f"Seal {self.seal_date} ({self.status})"


class Record(models.Model):
    """Any fingerprinted entry: a reading, correction, handover, corrective action or delivery
    confirmation.

    A record is never edited or deleted once saved (REQ_F206). A mistake is fixed with a new
    correction record linked to the original (REQ_F207, in FYP2).
    """

    class Type(models.TextChoices):
        READING = "reading", "Reading"
        CORRECTION = "correction", "Correction"
        HANDOVER = "handover", "Handover"
        CORRECTIVE_ACTION = "corrective_action", "Corrective action"
        DELIVERY_CONFIRMATION = "delivery_confirmation", "Delivery confirmation"

    class Status(models.TextChoices):
        PENDING_SEAL = "Pending Seal", "Pending Seal"
        SEALED = "Sealed", "Sealed"

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="records")
    # A reading always has a product, a logger and a temperature (see the constraint below).
    # Other record types, which come in FYP2, may not.
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, null=True, blank=True, related_name="records"
    )
    logger = models.ForeignKey(
        DataLogger, on_delete=models.PROTECT, null=True, blank=True, related_name="records"
    )
    record_type = models.CharField(max_length=30, choices=Type.choices, default=Type.READING)
    recorded_at = models.DateTimeField(help_text="When the reading was taken or the event happened.")
    temperature_c = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    location = models.CharField(max_length=200, blank=True)

    # UC006, REQ_F205: filled in when the record is saved (coldchain/fingerprints.py).
    salt = models.CharField(max_length=64, blank=True, help_text="Hex.")
    fingerprint = models.CharField(max_length=64, blank=True, help_text="Hex SHA-256, 64 digits.")

    # UC008: the daily seal links the record to its seal, stores its Merkle proof
    # ({"index", "size", "path"}) and sets the status to Sealed (coldchain/sealing.py).
    seal = models.ForeignKey(
        Seal, on_delete=models.PROTECT, null=True, blank=True, related_name="records"
    )
    merkle_proof = models.JSONField(null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING_SEAL)

    # When the record was saved in Immutal. On the dashboard, this is what "imported" means.
    # default=timezone.now, not auto_now_add, so that seed_demo can set past dates.
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            # REQ_F203: a logger has at most one reading at a given time.
            models.UniqueConstraint(
                fields=["logger", "recorded_at"],
                condition=Q(record_type="reading"),
                name="unique_reading_per_logger_time",
                violation_error_message="This logger already has a reading at this time.",
            ),
            models.CheckConstraint(
                condition=~Q(record_type="reading")
                | Q(product__isnull=False, logger__isnull=False, temperature_c__isnull=False),
                name="reading_needs_product_logger_temp",
                violation_error_message="A reading needs a product, a logger and a temperature.",
            ),
        ]
        indexes = [
            # The dashboard counts a company's records by the day they were saved, and by status.
            models.Index(fields=["company", "created_at"], name="record_company_created_idx"),
            models.Index(fields=["company", "status"], name="record_company_status_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.get_record_type_display()} {self.pk}"


def _import_upload_path(record_import: "RecordImport", file_name: str) -> str:
    """Where an uploaded file waits: a random name, so two uploads never clash."""
    return f"imports/{uuid.uuid4().hex}{Path(file_name).suffix.lower()}"


class RecordImport(models.Model):
    """One .csv or .xlsx file of readings that an operator imports (UC004).

    The file is checked and previewed when it is uploaded, then imported in the background once
    the operator starts it (REQ_NF02). The counts say what happened to its rows: saved, skipped
    because the reading was already saved (REQ_F203), or rejected (REQ_F202).
    """

    class Status(models.TextChoices):
        # Ready: checked and waiting for the operator to start it. Then Importing, which ends in
        # Done, or Failed if the import stopped (the readings saved until then are kept).
        READY = "Ready", "Ready"
        IMPORTING = "Importing", "Importing"
        DONE = "Done", "Done"
        FAILED = "Failed", "Failed"

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="record_imports")
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="record_imports"
    )
    file = models.FileField(
        upload_to=_import_upload_path, blank=True, help_text="Deleted when the import ends."
    )
    file_name = models.CharField(max_length=255, help_text="The file's name on the operator's computer.")
    file_size = models.PositiveBigIntegerField(help_text="In bytes.")
    columns = models.JSONField(default=list, help_text="The column names in the file's first row.")
    preview = models.JSONField(default=list, help_text="The first 10 rows, for the import page.")
    rows_expected = models.PositiveIntegerField(
        null=True, blank=True, help_text="About how many rows the file has, for the progress bar."
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.READY)
    rows_done = models.PositiveIntegerField(default=0)
    saved_count = models.PositiveIntegerField(default=0, help_text="New readings saved.")
    duplicate_count = models.PositiveIntegerField(
        default=0, help_text="Rows skipped because the reading was already saved (REQ_F203)."
    )
    rejected_count = models.PositiveIntegerField(
        default=0, help_text="Rows not saved, each listed with its reason (REQ_F202)."
    )
    error = models.TextField(blank=True, help_text="Why the import failed, in plain words.")
    created_at = models.DateTimeField(default=timezone.now)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    # The import moves this on after each batch of rows. If it stops moving, the import stopped.
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return f"Import {self.pk}: {self.file_name} ({self.status})"


class ImportRejectedRow(models.Model):
    """A row of an imported file that wasn't saved, and why (REQ_F202)."""

    record_import = models.ForeignKey(
        RecordImport, on_delete=models.CASCADE, related_name="rejected_rows"
    )
    row_number = models.PositiveIntegerField(
        help_text="As the spreadsheet numbers it: the column names are row 1."
    )
    reason = models.TextField()
    values = models.JSONField(help_text="The row's five required values, as text, as in the file.")

    class Meta:
        ordering = ["record_import", "row_number"]
        indexes = [
            models.Index(fields=["record_import", "row_number"], name="rejected_row_import_idx"),
        ]

    def __str__(self) -> str:
        return f"Row {self.row_number} of import {self.record_import_id}"
