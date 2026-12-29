"""Record fingerprints (UC006, REQ_F205).

Every new record gets a random 16-byte salt and a salted SHA-256 fingerprint of its fields:

    fingerprint = SHA-256(salt || canonical JSON of the record's fields)

The canonical JSON follows RFC 8785 with integers and strings only, so a record always has
exactly the same bytes: member names sorted, no spaces, the time in Malaysia time and the
temperature in hundredths of a degree. Changing any field, or the salt, changes the
fingerprint. The salt stops anyone guessing a reading by hashing likely values (SCN-6 A1).

The fields are those of SCN-6 step 2, except the record ID: an import saves its records without
reading their IDs back (record_import._insert_all), so the fingerprint is made before there is
one. A reading is still identified uniquely, by its logger and time (REQ_F203), and the company
is included, so a record can't be passed off as another company's.
"""

import hashlib
import json
import secrets
from decimal import Decimal

from .dates import MALAYSIA
from .models import Record

SALT_BYTES = 16
# Bumped if the fields or their encoding ever change, so old fingerprints still verify.
FINGERPRINT_VERSION = 1


def canonical_fields(record: Record) -> str:
    """The record's fields as RFC 8785 canonical JSON (SCN-6 step 2)."""
    fields = {
        "v": FINGERPRINT_VERSION,
        "company": record.company_id,
        "type": record.record_type,
        "logger": record.logger.code if record.logger_id else None,
        "product": record.product.code if record.product_id else None,
        "location": record.location,
        # Malaysia time, as ISO 8601. isoformat() adds microseconds only when there are some.
        "recorded_at": record.recorded_at.astimezone(MALAYSIA).isoformat(),
        "temperature_cC": _hundredths(record.temperature_c),
    }
    # sort_keys and these separators give RFC 8785's bytes for strings, integers and null.
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hundredths(value: Decimal | None) -> int | None:
    """°C as a whole number of hundredths, so the encoding never depends on float rounding."""
    if value is None:
        return None
    hundredths = Decimal(value) * 100
    if hundredths != hundredths.to_integral_value():
        raise ValueError(f"temperature {value} has more than two decimal places")
    return int(hundredths)


def compute_fingerprint(record: Record, salt_hex: str) -> str:
    """The salted SHA-256 fingerprint, as 64 hex digits (SCN-6 step 3)."""
    salt = bytes.fromhex(salt_hex)
    if len(salt) != SALT_BYTES:
        raise ValueError(f"a salt is {SALT_BYTES} bytes")
    return hashlib.sha256(salt + canonical_fields(record).encode("utf-8")).hexdigest()


# REQ_F205, SCN-6
def give_fingerprints(records: list[Record]) -> None:
    """Gives each unsaved record a new salt and its fingerprint (SCN-6 steps 1 to 3).

    Raises if any record can't be fingerprinted, so the caller's batch is not saved and no
    record exists without a fingerprint (SCN-6 E1).
    """
    for record in records:
        record.salt = secrets.token_hex(SALT_BYTES)
        record.fingerprint = compute_fingerprint(record, record.salt)


def fingerprint_matches(record: Record) -> bool:
    """Whether the record's current fields and salt still give its stored fingerprint."""
    try:
        return bool(record.salt) and compute_fingerprint(record, record.salt) == record.fingerprint
    except ValueError:
        return False
