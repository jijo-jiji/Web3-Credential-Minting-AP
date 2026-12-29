"""Public record verification (UC010, SCN-10): GET /api/v1/verify/records/<record ID>/.

- REQ_F401: no login, account or wallet.
- REQ_F402: the fingerprint is recomputed, the proof rebuilds the root, and the root is read
  from the contract. If the chain can't be reached there is no result: never VERIFIED unchecked.
- REQ_F406: the answer holds only the record asked for, never other company data.
- REQ_NF13: at most 30 requests a minute from one IP address.
"""

import re

from django.conf import settings
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from .chain import ChainError, ChainNotConfigured, SealContract
from .dates import MALAYSIA
from .models import Record
from .sealing import Verdict, check_record

# Record IDs as the SRS and STP write them: REC-<year saved>-<number>, e.g. REC-2027-000101.
RECORD_CODE = re.compile(r"^REC-(\d{4})-(\d{6,})$")

# The banner words and sentences of SCN-10, exactly.
RESULTS = {
    Verdict.VERIFIED: ("VERIFIED", "This record has not been changed since it was sealed on {date}."),
    Verdict.MISMATCH: ("MISMATCH", "This record does not match its blockchain seal. "
                                   "It may have been changed after {date}."),
    Verdict.PENDING: ("PENDING", "This record will be sealed tonight. Please verify again after 00:05."),
}
NOT_FOUND = "Record not found. Please check the record ID."
UNAVAILABLE = "Verification is temporarily unavailable. Please try again later."


def record_code(record: Record) -> str:
    """The record ID people see: REC-2027-000101."""
    return f"REC-{record.created_at.astimezone(MALAYSIA).year}-{record.pk:06d}"


def find_record(code: str) -> Record | None:
    """The record a record ID names, or None for a wrong format or an unknown ID."""
    match = RECORD_CODE.match(code.strip().upper())
    if not match:
        return None
    record = (Record.objects.select_related("company", "logger", "product", "seal")
              .filter(pk=int(match.group(2))).first())
    if record is None or record_code(record) != f"REC-{match.group(1)}-{int(match.group(2)):06d}":
        return None
    return record


def _date(day) -> str:
    return day.strftime("%d/%m/%Y")


class VerifyThrottle(AnonRateThrottle):
    """REQ_NF13: 30 a minute per IP address, logged in or not (TBD-6 may tune it)."""

    scope = "verify"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


# UC010
class VerifyRecordView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [VerifyThrottle]

    def get(self, request, code: str):
        record = find_record(code)
        if record is None:
            return Response({"detail": NOT_FOUND}, status=404)
        try:
            verdict = check_record(record, SealContract.reader_from_settings())
        except (ChainError, ChainNotConfigured):
            return Response({"detail": UNAVAILABLE}, status=503)

        seal = record.seal if verdict != Verdict.PENDING else None
        word, sentence = RESULTS[verdict]
        return Response({
            "result": word,
            "message": f"{word}: {sentence.format(date=_date(seal.seal_date) if seal else '')}",
            # REQ_F406: this record only.
            "record": {
                "id": record_code(record),
                "type": record.get_record_type_display(),
                "company": record.company.name,
                "logger": record.logger.code if record.logger_id else None,
                "product": record.product.code if record.product_id else None,
                "location": record.location,
                "recorded_at": record.recorded_at.astimezone(MALAYSIA).isoformat(),
                "temperature_c": float(record.temperature_c) if record.temperature_c is not None else None,
                "fingerprint": record.fingerprint,
            },
            "seal": None if seal is None else {
                "date": seal.seal_date.isoformat(),
                "merkle_root": seal.merkle_root,
                "contract_address": seal.contract_address,
                "tx_hash": seal.tx_hash,
                "tx_url": f"{settings.EXPLORER_TX_URL}{seal.tx_hash}" if seal.tx_hash else None,
            },
            # UC012 comes later; a certificate is only ever offered for VERIFIED.
            "certificate_available": False,
        })
