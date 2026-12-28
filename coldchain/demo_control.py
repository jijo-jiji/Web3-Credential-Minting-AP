"""The demo control page, /demo/: the FYP1 demo's terminal steps as buttons.

A presenter's tool, not part of Immutal. It works only with DEBUG on (never on a live server) and
only for a superuser. "Change to 4.0 °C" plays the insider with database access: it writes past
the app to the database, which is what the seal is there to expose. No user of Immutal can edit a
record (REQ_F206).

Open it at 127.0.0.1, not localhost: the web app's login is a cookie on localhost, and browsers
share cookies between ports, so one login would replace the other.
"""

import threading
from datetime import date, timedelta
from decimal import Decimal
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .chain import ChainError, ChainNotConfigured, SealContract
from .chain_check import check_contract
from .dates import malaysia_day_bounds, malaysia_today
from .day_check import DayCheck, check_day
from .fingerprints import compute_fingerprint, fingerprint_matches
from .models import Record, Seal
from .sealing import seal_day
from .verification import record_code

TAMPERED = Decimal("4.0")
SAMPLES = 5
SESSION_KEY = "demo_tampered"  # IDs changed from this page, so they stay listed

_sealing = threading.Lock()


def demo_only(view):
    """404 with DEBUG off, whoever asks; the admin's login page for anyone but a superuser."""

    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not settings.DEBUG:
            raise Http404
        if request.user.is_authenticated and not request.user.is_superuser:
            raise Http404
        return staff_member_required(view)(request, *args, **kwargs)

    return never_cache(wrapped)


@demo_only
@require_GET
def page(request):
    today = malaysia_today()
    day = today - timedelta(days=1)
    pending = Record.objects.filter(status=Record.Status.PENDING_SEAL)
    ready = pending.filter(created_at__lt=malaysia_day_bounds(today)[0]).count()
    seal = Seal.objects.filter(status=Seal.Status.CONFIRMED).order_by("-seal_date").first()
    return render(request, "coldchain/demo_control.html", {
        "app_url": _app_url(),
        "day": day,
        "ready": ready,
        "saved_today": pending.count() - ready,
        "day_seal": Seal.objects.filter(seal_date=day).first(),
        "seal": seal,
        "tx_url": f"{settings.EXPLORER_TX_URL}{seal.tx_hash}" if seal and seal.tx_hash else "",
        "samples": _samples(request, seal) if seal else [],
        "tampered": TAMPERED,
    })


@demo_only
@require_POST
def connection(request):
    try:
        reader = SealContract.reader_from_settings()
        sealer = SealContract(reader.w3, reader.address, settings.SEALER_PRIVATE_KEY or None, settings.CHAIN_ID)
        problems = [check.text for check in check_contract(sealer, settings.CHAIN_ID) if not check.ok]
    except ChainNotConfigured as err:
        problems = [str(err)]
    except Exception as err:  # noqa: BLE001 - never show a message that could hold the key or the RPC address
        problems = [f"Ethereum Sepolia can't be reached ({type(err).__name__}). Check the internet connection."]
    if problems:
        messages.error(request, "Not ready to seal: " + "; ".join(problems))
    else:
        messages.success(request, "Connected to Ethereum Sepolia. Ready to seal.")
    return _back("connection")


@demo_only
@require_POST
def seal(request):
    """Seals yesterday, as the 00:05 job would. The same seal_day as the command, without retries."""
    today = malaysia_today()
    day = today - timedelta(days=1)
    # The date the presenter confirmed: a page left open past midnight must not seal another one.
    if request.POST.get("day") != day.isoformat():
        messages.error(request, "The date has changed since this page was opened. Nothing was sealed: check the date below.")
        return _back("seal")
    # Without records, seal_day would close the day as "No records".
    if not Record.objects.filter(status=Record.Status.PENDING_SEAL,
                                 created_at__lt=malaysia_day_bounds(today)[0]).exists():
        messages.error(request, "There are no readings to seal. Import a file the day before.")
        return _back("seal")
    if not _sealing.acquire(blocking=False):
        messages.error(request, "Sealing is already running. Wait a moment, then reload this page.")
        return _back("seal")
    try:
        result = seal_day(day, retries=0)
    except ChainNotConfigured as err:
        messages.error(request, f"Not sealed: {err}")
        return _back("seal")
    finally:
        _sealing.release()
    if result.status == Seal.Status.CONFIRMED:
        messages.success(request, f"Sealed. {result.record_count:,} readings of {day:%d/%m/%Y} are now "
                                  "protected by one transaction on Ethereum Sepolia.")
    else:
        messages.error(request, f"Not confirmed: {result.error} You can press Seal again: a day already on "
                                "the blockchain is never sent twice.")
    return _back("seal")


@demo_only
@require_POST
def check(request):
    try:
        day = date.fromisoformat(request.POST.get("day", ""))
        result = check_day(day, SealContract.reader_from_settings())
    except ValueError:
        messages.error(request, "Choose a sealed day.")
        return _back("result")
    except (ChainError, ChainNotConfigured):
        messages.error(request, "The day couldn't be checked: Ethereum Sepolia can't be reached.")
        return _back("result")
    if result.other_contract:
        messages.warning(request, f"This seal names another contract, {result.contract_address}. "
                                  "Trust the result only if that was an earlier Immutal deployment.")
    if result.result == DayCheck.COMPLETE:
        messages.success(request, f"Complete. All {result.found:,} records of {day:%d/%m/%Y} are there and unchanged.")
    elif result.result == DayCheck.INCOMPLETE:
        # Listed below, so a change made elsewhere can be put back here too.
        _remember(request, [record.pk for record in result.changed[:SAMPLES]])
        messages.error(request, f"The day doesn't match its seal. Missing: {result.missing_count:,}. "
                                f"Changed: {len(result.changed):,}.")
    else:
        messages.error(request, f"{result.result}: there is no finished seal for {day:%d/%m/%Y}.")
    return _back("result")


@demo_only
@require_POST
def tamper(request, pk: int):
    """What an insider with database access could do: past the app, straight to the table."""
    changed = Record.objects.filter(
        pk=pk, record_type=Record.Type.READING, status=Record.Status.SEALED, seal__status=Seal.Status.CONFIRMED,
    ).exclude(temperature_c=TAMPERED).update(temperature_c=TAMPERED)
    if changed:
        _remember(request, [pk])
        messages.warning(request, f"{_code(pk)} was changed to {TAMPERED} °C in the database. Press Verify to see "
                                  "whether anyone can tell.")
    else:
        messages.error(request, "Nothing was changed: only a sealed reading can be used here.")
    return _back("tamper")


@demo_only
@require_POST
def restore(request, pk: int):
    record = Record.objects.select_related("logger", "product").filter(pk=pk).first()
    original = original_temperature(record) if record else None
    if original is None:
        messages.error(request, "The original temperature couldn't be found, so nothing was changed.")
    else:
        Record.objects.filter(pk=pk).update(temperature_c=original)
        messages.success(request, f"{_code(pk)} is back to {original:.1f} °C.")
    return _back("tamper")


def original_temperature(record: Record) -> Decimal | None:
    """The one temperature that gives the record's fingerprint, or None if more than that changed.

    The original isn't kept anywhere, and doesn't need to be: with the record's own salt, only the
    right value gives the fingerprint made when it was saved. Tries all the import accepts.
    """
    current = record.temperature_c
    try:
        for hundredths in range(-10_000, 10_001):
            record.temperature_c = Decimal(hundredths) / 100
            if compute_fingerprint(record, record.salt) == record.fingerprint:
                return record.temperature_c
    except ValueError:  # a damaged salt
        pass
    finally:
        record.temperature_c = current
    return None


def _samples(request, seal: Seal) -> list[dict]:
    """Readings to tamper with: those changed already, then the first freezing ones. A day
    without any uses its warmest."""
    readings = seal.records.filter(record_type=Record.Type.READING).select_related("logger", "product")
    changed = list(readings.filter(pk__in=request.session.get(SESSION_KEY, [])))
    others = readings.exclude(pk__in=[record.pk for record in changed]).exclude(temperature_c=TAMPERED)
    wanted = max(SAMPLES - len(changed), 1)
    others = list(others.filter(temperature_c__lt=0).order_by("id")[:wanted]) or list(
        others.order_by("-temperature_c", "id")[:wanted])
    return [
        {"record": record, "code": record_code(record), "changed": not fingerprint_matches(record)}
        for record in sorted(changed + others, key=lambda record: record.pk)
    ]


def _remember(request, pks: list[int]) -> None:
    request.session[SESSION_KEY] = sorted({*request.session.get(SESSION_KEY, []), *pks})


def _code(pk: int) -> str:
    return record_code(Record.objects.get(pk=pk))


def _app_url() -> str:
    """The web app's address: the frontend this server accepts logins from."""
    return settings.CSRF_TRUSTED_ORIGINS[0] if settings.CSRF_TRUSTED_ORIGINS else "http://localhost:3000"


def _back(section: str):
    response = redirect("demo-control")
    response["Location"] += f"#{section}"
    return response
