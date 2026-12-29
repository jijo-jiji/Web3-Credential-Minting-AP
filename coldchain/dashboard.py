"""The operator dashboard's figures (UC022, REQ_F702).

The answer has exactly the shape of DashboardSummary in frontend/lib/types.ts.
"""

import re
from datetime import date

from django.conf import settings
from django.db.models import Count, Q, QuerySet
from rest_framework.exceptions import ValidationError

from .dates import malaysia_day_bounds, malaysia_today
from .models import Company, Product, Record, Seal

_DATE_FORMAT = re.compile(r"\d{4}-\d{2}-\d{2}")
_DATE_MESSAGE = "Enter the date as YYYY-MM-DD, for example 2027-03-02."


def parse_date(raw: str | None) -> date:
    """The ?date= filter: a Malaysia date. Without one, today in Malaysia."""
    if not raw:
        return malaysia_today()
    if not _DATE_FORMAT.fullmatch(raw):
        raise ValidationError({"date": [_DATE_MESSAGE]})
    try:
        return date.fromisoformat(raw)
    except ValueError:  # A day that doesn't exist, such as 2027-02-30
        raise ValidationError({"date": [_DATE_MESSAGE]}) from None


def parse_product(company: Company, raw: str | None) -> Product | None:
    """The ?product= filter: a product code of the user's own company. Without one, all products."""
    if not raw:
        return None
    try:
        return Product.objects.get(company=company, code=raw)
    except Product.DoesNotExist:
        # The same answer whether the code is unknown or belongs to another company (REQ_NF04).
        raise ValidationError({"product": [f'Your company has no product with the code "{raw}".']}) from None


def dashboard_summary(company: Company, day: date, product: Product | None = None) -> dict:
    """The six dashboard figures for one company on one Malaysia date, for one product or all."""
    day_start, next_day_start = malaysia_day_bounds(day)

    records = Record.objects.filter(company=company)
    if product is not None:
        records = records.filter(product=product)

    return {
        "date": day.isoformat(),
        "product": product.code if product else None,
        # Records saved on that Malaysia date
        "records_imported_today": records.filter(
            created_at__gte=day_start, created_at__lt=next_day_start
        ).count(),
        # Records saved on or before that date that are still waiting for a confirmed seal.
        # A record stays Pending Seal until Azizi's seal marks it Sealed (UC008).
        "records_pending_seal": records.filter(
            created_at__lt=next_day_start, status=Record.Status.PENDING_SEAL
        ).count(),
        "last_seal": _last_seal(company, product, records, day),
        # TODO(UC015, FYP2): count the company's open excursion cases.
        "open_excursion_cases": 0,
        # TODO(UC017 to UC019, FYP2): count the company's shipments still on the way.
        "active_shipments": 0,
        # TODO(UC021, FYP2): the latest excursion alerts.
        "recent_alerts": [],
        "warnings": {
            # TODO(UC021, REQ_F701): true when an alert email still failed after all retries.
            "alert_not_delivered": False,
            # TODO(UC014, REQ_F503): readings saved as "No rule set" because their product has no rule.
            "readings_without_rule": 0,
        },
    }


def _last_seal(
    company: Company, product: Product | None, records: QuerySet[Record], day: date
) -> dict | None:
    """The latest seal before that date that holds this company's records (and product's, if
    filtered), or that should have held them but failed. None if there's no seal yet.

    A seal holds every company's records, so record_count counts only this company's records
    in it: no other company's volume leaks (REQ_NF04).
    """
    own_records = Q(records__company=company)
    if product is not None:
        own_records &= Q(records__product=product)

    seal = (
        Seal.objects.filter(seal_date__lt=day)
        .annotate(own_count=Count("records", filter=own_records))
        .filter(own_count__gt=0)
        .order_by("-seal_date")
        .first()
    )
    own_count = seal.own_count if seal else 0

    # REQ_F303: a failed seal newer than that one comes first, so the operator sees the failure
    # and not only the older Confirmed seal.
    failed_seals = Seal.objects.filter(status=Seal.Status.FAILED, seal_date__lt=day)
    if seal is not None:
        failed_seals = failed_seals.filter(seal_date__gt=seal.seal_date)
    for failed_seal in failed_seals.order_by("-seal_date"):
        missed_count = _missed_records(records, failed_seal).count()
        if missed_count:
            seal, own_count = failed_seal, missed_count
            break

    if seal is None:
        return None
    return {
        "date": seal.seal_date.isoformat(),
        "status": seal.status,
        "record_count": own_count,
        "tx_url": f"{settings.EXPLORER_TX_URL}{seal.tx_hash}" if seal.tx_hash else None,
    }


def _missed_records(records: QuerySet[Record], failed_seal: Seal) -> QuerySet[Record]:
    """The records a failed seal should have sealed.

    A failed seal holds no records: they stay Pending Seal and go into the next seal (REQ_F303).
    So these are the records saved by the end of its day that are still waiting, or that a later
    seal has picked up since.
    """
    _, day_end = malaysia_day_bounds(failed_seal.seal_date)
    return records.filter(created_at__lt=day_end).filter(
        Q(seal__isnull=True) | Q(seal__seal_date__gt=failed_seal.seal_date)
    )
