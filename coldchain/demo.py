"""Demo data for the operator dashboard: the STP data for TC022.1 and TC022.2.

`python manage.py seed_demo` and the tests both use it, so they always agree.

- ColdLink Logistics Sdn Bhd imports its loggers' files once a day at 17:30:
  - 01/03/2027: 228 records, sealed that night in a Confirmed seal whose root and
    transaction hash are obviously fake.
  - 02/03/2027: 216 records (144 HBV-01 and 72 INS-01), not sealed yet.
- MediChill Sdn Bhd is a new company with no data.

Running it again is safe: it never adds the records twice, and it resets the demo passwords.
"""

import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import transaction

from .dates import malaysia_time
from .models import Company, DataLogger, Product, Record, Seal, UserProfile

COLDLINK = "ColdLink Logistics Sdn Bhd"
MEDICHILL = "MediChill Sdn Bhd"

# For local demos only: seed_demo refuses to run unless DEBUG is on.
DEMO_PASSWORD = "immutal-demo"

# Obviously fake, so nobody mistakes the demo seal for a real one.
FAKE_MERKLE_ROOT = "0x" + "deadbeef" * 8
FAKE_TX_HASH = "0x" + "0" * 63 + "1"

SEALED_DAY = date(2027, 3, 1)
OPEN_DAY = date(2027, 3, 2)

Role = UserProfile.Role

# Username, first name, company, role
USERS = [
    ("coldlink.operator", "Aiman", COLDLINK, Role.OPERATOR),
    ("coldlink.qa", "Siti", COLDLINK, Role.QA_OFFICER),
    ("medichill.operator", "Hafiz", MEDICHILL, Role.OPERATOR),
]

# Both are kept at 2.0 to 8.0 °C. Their temperature rules come with UC013.
PRODUCTS = [("HBV-01", "Hepatitis B vaccine"), ("INS-01", "Insulin")]

# Logger code, location
LOGGERS = [
    ("TRIX8-0001", "Cold Room A"),
    ("TRIX8-0002", "Cold Room B"),
    ("TRIX8-0003", "Delivery truck 2"),
]


@dataclass
class DemoResult:
    logins: list[tuple[str, str, str]]  # username, role, company
    records_added: int


@transaction.atomic
def create_demo_data(password: str = DEMO_PASSWORD, with_readings: bool = True) -> DemoResult:
    """The companies, logins and products, and unless with_readings is False, ColdLink's loggers,
    readings and seal for TC022.1.

    Without readings the database holds only real data once a file is imported: the FYP1 demo
    imports a Nepal logger file, and Azizi's daily seal makes the real seals.
    """
    companies = {name: Company.objects.get_or_create(name=name)[0] for name in (COLDLINK, MEDICHILL)}
    logins = [
        _demo_user(username, first_name, companies[company], role, password)
        for username, first_name, company, role in USERS
    ]

    coldlink = companies[COLDLINK]
    products = {
        code: Product.objects.get_or_create(company=coldlink, code=code, defaults={"name": name})[0]
        for code, name in PRODUCTS
    }
    if not with_readings:
        return DemoResult(logins=logins, records_added=0)

    loggers = {
        location: DataLogger.objects.get_or_create(
            company=coldlink,
            code=code,
            defaults={"device_model": "LogTag TRIX-8", "location": location},
        )[0]
        for code, location in LOGGERS
    }

    records_added = 0
    if not Record.objects.filter(company=coldlink).exists():
        records_added = _add_coldlink_records(coldlink, products, loggers)
    return DemoResult(logins=logins, records_added=records_added)


def _demo_user(username: str, first_name: str, company: Company, role: Role, password: str):
    user, _ = get_user_model().objects.get_or_create(
        username=username, defaults={"first_name": first_name}
    )
    user.set_password(password)
    user.save(update_fields=["password"])
    UserProfile.objects.update_or_create(user=user, defaults={"company": company, "role": role})
    return (username, role.label, company.name)


def _add_coldlink_records(company: Company, products: dict, loggers: dict) -> int:
    hbv, ins = products["HBV-01"], products["INS-01"]
    room_a, room_b, truck = loggers["Cold Room A"], loggers["Cold Room B"], loggers["Delivery truck 2"]
    rng = random.Random(2027)  # The same temperatures every time

    def readings(logger, product, last_reading: datetime, count: int, every_minutes: int,
                 saved_at: datetime, coolest: float, warmest: float) -> list[Record]:
        """`count` readings, one every `every_minutes` up to `last_reading`, all saved at `saved_at`."""
        return [
            Record(
                company=company,
                product=product,
                logger=logger,
                record_type=Record.Type.READING,
                recorded_at=last_reading - timedelta(minutes=every_minutes * (count - 1 - i)),
                temperature_c=Decimal(f"{rng.uniform(coolest, warmest):.1f}"),
                location=logger.location,
                created_at=saved_at,
            )
            for i in range(count)
        ]

    # 01/03/2027: the files imported at 17:30 cover the 24 hours before, plus a delivery run.
    saved_at = malaysia_time(SEALED_DAY, 17, 30)
    last_reading = malaysia_time(SEALED_DAY, 17, 20)
    sealed_day = (
        readings(room_a, hbv, last_reading, 144, 10, saved_at, 3.5, 6.0)
        + readings(room_b, ins, last_reading, 72, 20, saved_at, 3.5, 6.0)
        + readings(truck, hbv, malaysia_time(SEALED_DAY, 10, 50), 12, 10, saved_at, 4.5, 7.0)
    )

    # 02/03/2027: the next day's files, 144 HBV-01 and 72 INS-01 readings, not sealed yet.
    saved_at = malaysia_time(OPEN_DAY, 17, 30)
    last_reading = malaysia_time(OPEN_DAY, 17, 20)
    open_day = readings(room_a, hbv, last_reading, 144, 10, saved_at, 3.5, 6.0) + readings(
        room_b, ins, last_reading, 72, 20, saved_at, 3.5, 6.0
    )

    # That night the daily seal sealed 01/03/2027. In real use, Azizi's daily seal (UC008) does
    # this and fills in the fingerprints and Merkle proofs, which stay empty here.
    seal, _ = Seal.objects.get_or_create(
        seal_date=SEALED_DAY,
        defaults={
            "merkle_root": FAKE_MERKLE_ROOT,
            "record_count": len(sealed_day),
            "tx_hash": FAKE_TX_HASH,
            "status": Seal.Status.CONFIRMED,
        },
    )
    for record in sealed_day:
        record.seal = seal
        record.status = Record.Status.SEALED

    Record.objects.bulk_create(sealed_day + open_day)
    return len(sealed_day) + len(open_day)
