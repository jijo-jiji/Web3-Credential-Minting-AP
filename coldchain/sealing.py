"""The daily seal (UC008, SCN-8) and the record check it makes possible (UC010, REQ_F402).

At 00:05 Malaysia time the scheduler runs `python manage.py seal_day`, which seals the previous
day. Until TBD-8 picks the scheduler, run it by hand or from cron.

1. Collect every record still "Pending Seal" that was saved before the end of the day. That
   includes records left over from an earlier failed seal (SCN-8 E1).
2. Build an RFC 9162 Merkle tree over their fingerprints (merkle.py).
3. Send sealDay(YYYYMMDD, root) from the sealer wallet and wait for the receipt.
4. Save the transaction hash, block number and each record's Merkle proof, mark the records
   "Sealed" and the seal "Confirmed".

A day with no records sends nothing and is recorded as "No records" (SCN-8 A1). A failed try
is retried up to 3 times, 10 minutes apart; after that the seal is "Failed", its records stay
"Pending Seal" and go into the next seal (REQ_F303).
"""

import logging
import time
from collections.abc import Callable
from datetime import date

from django.conf import settings
from django.db import transaction

from .chain import ZERO_ROOT, ChainError, ChainNotConfigured, SealContract, SealReceipt
from .dates import malaysia_day_bounds
from .fingerprints import compute_fingerprint, give_fingerprints
from .merkle import leaf_hash, root_and_paths, root_from_path
from .models import Record, Seal

log = logging.getLogger(__name__)

PROOF_BATCH = 1000


class SealConflict(Exception):
    """The contract already holds a different root for the day. A stored root can never be
    replaced (REQ_F304), so retrying can't help: someone has to look at it."""


def _to_hex(value: bytes) -> str:
    return "0x" + value.hex()


# UC008, REQ_F301 to REQ_F303
def seal_day(day: date, contract: SealContract | None = None, *, retries: int | None = None,
             retry_delay: float | None = None, sleep: Callable[[float], None] = time.sleep) -> Seal:
    """Seals the records of one Malaysia date and returns its Seal.

    Running it again is safe: a Confirmed or No records day is left as it is, and a day whose
    root is already on the chain is confirmed without sending a second transaction.
    """
    retries = settings.SEAL_RETRIES if retries is None else retries
    retry_delay = settings.SEAL_RETRY_DELAY_SECONDS if retry_delay is None else retry_delay

    seal = Seal.objects.filter(seal_date=day).first()
    if seal and seal.status in (Seal.Status.CONFIRMED, Seal.Status.NO_RECORDS):
        log.info("seal %s is already %s", day, seal.status)
        return seal

    records = _pending_records(day)
    if not records:
        if seal and seal.status == Seal.Status.FAILED:
            # Its records have gone into a later seal since. Keep the failure in the history.
            return seal
        # SCN-8 A1: no transaction is sent.
        seal, _ = Seal.objects.update_or_create(
            seal_date=day,
            defaults={"status": Seal.Status.NO_RECORDS, "record_count": 0, "merkle_root": "", "error": ""},
        )
        log.info("seal %s: no records to seal", day)
        return seal

    # SCN-8 step 2
    leaves = [leaf_hash(bytes.fromhex(record.fingerprint)) for record in records]
    root, paths = root_and_paths(leaves)

    if contract is None:
        try:
            contract = SealContract.from_settings()
        except ChainNotConfigured as err:
            _fail(day, root, len(records), "", str(err))
            raise

    # A transaction an earlier run sent for this same root. An interrupted run (still Pending)
    # waits for it; any other earlier run gave up on it, so this run sends afresh, but can still
    # use it to find the block if it was mined late.
    earlier_tx = seal.tx_hash if seal and seal.merkle_root == _to_hex(root) else ""
    resume_tx = earlier_tx if seal and seal.status == Seal.Status.PENDING else ""
    seal, _ = Seal.objects.update_or_create(
        seal_date=day,
        defaults={
            "merkle_root": _to_hex(root),
            "record_count": len(records),
            "contract_address": contract.address,
            "status": Seal.Status.PENDING,
            "tx_hash": resume_tx,
            "block_no": None,
            "attempts": 0,
            "error": "",
        },
    )

    error = ""
    for attempt in range(retries + 1):
        if attempt:
            log.warning("seal %s: try %d of %d in %ss", day, attempt + 1, retries + 1, retry_delay)
            sleep(retry_delay)
        seal.attempts += 1
        seal.save(update_fields=["attempts"])
        try:
            receipt = _send_or_recover(contract, seal, day, root, earlier_tx)
        except SealConflict as err:
            return _fail(day, root, len(records), contract.address, str(err))
        except ChainError as err:
            error = str(err)
            log.warning("seal %s: %s", day, error)
            continue
        _confirm(seal, records, paths, receipt)
        log.info("seal %s confirmed: %d records, transaction %s", day, len(records), receipt.tx_hash)
        return seal

    return _fail(day, root, len(records), contract.address,
                 f"Failed after {retries + 1} tries: {error}")


def _pending_records(day: date) -> list[Record]:
    """Every Pending Seal record saved before the day ended, oldest first (SCN-8 step 1)."""
    _, day_end = malaysia_day_bounds(day)
    records = list(
        Record.objects.filter(status=Record.Status.PENDING_SEAL, created_at__lt=day_end)
        .select_related("logger", "product")
        .order_by("created_at", "id")
    )
    # Records saved before fingerprinting existed (UC006), such as seed_demo's: fingerprint
    # them now, or they could never be sealed. New records get theirs when they are saved.
    unfingerprinted = [record for record in records if not record.fingerprint]
    if unfingerprinted:
        log.warning("seal %s: fingerprinting %d records saved without one", day, len(unfingerprinted))
        give_fingerprints(unfingerprinted)
        Record.objects.bulk_update(unfingerprinted, ["salt", "fingerprint"], batch_size=PROOF_BATCH)
    return records


def _send_or_recover(contract: SealContract, seal: Seal, day: date, root: bytes,
                     earlier_tx: str) -> SealReceipt | None:
    """Sends the seal, unless a transaction for this root is already on the chain or on its way.

    Returns None only when the root is on the chain but its transaction is unknown.
    """
    stored = contract.root_of(day)
    if stored == root:
        # Mined after an earlier try stopped waiting for it.
        for tx_hash in dict.fromkeys(filter(None, (seal.tx_hash, earlier_tx))):
            try:
                return contract.wait_for(tx_hash)
            except ChainError:
                continue
        return None
    if stored != ZERO_ROOT:
        raise SealConflict(
            f"The contract already holds root {_to_hex(stored)} for {day}, not {_to_hex(root)}. "
            "A stored root can't be replaced: check which records the earlier seal covered."
        )
    if not seal.tx_hash:
        seal.tx_hash = contract.send_seal(day, root)
        seal.save(update_fields=["tx_hash"])
    # Sent in this run, or by an interrupted one: wait for it rather than send a second one.
    return contract.wait_for(seal.tx_hash)


def _confirm(seal: Seal, records: list[Record], paths: list[list[bytes]], receipt: SealReceipt | None) -> None:
    """SCN-8 steps 5 and 6: proofs, Sealed records and a Confirmed seal, all or nothing."""
    size = len(records)
    for index, (record, path) in enumerate(zip(records, paths)):
        record.seal = seal
        record.status = Record.Status.SEALED
        record.merkle_proof = {"index": index, "size": size, "path": [_to_hex(h) for h in path]}
    with transaction.atomic():
        Record.objects.bulk_update(records, ["seal", "status", "merkle_proof"], batch_size=PROOF_BATCH)
        if receipt:
            seal.tx_hash, seal.block_no = receipt.tx_hash, receipt.block_number
        seal.status = Seal.Status.CONFIRMED
        seal.error = ""
        seal.save(update_fields=["tx_hash", "block_no", "status", "error"])


def _fail(day: date, root: bytes, count: int, address: str, error: str) -> Seal:
    """SCN-8 E1: the seal is Failed and its records stay Pending Seal for the next seal."""
    seal, _ = Seal.objects.update_or_create(
        seal_date=day,
        defaults={"status": Seal.Status.FAILED, "merkle_root": _to_hex(root), "record_count": count,
                  "contract_address": address, "error": error},
    )
    # TODO(UC021, TBD-2): email the company admins once an email provider is chosen.
    log.error("seal %s failed: %s", day, error)
    return seal


class Verdict:
    """The result words of the public verification page (REQ_F402)."""

    VERIFIED = "Verified"
    MISMATCH = "Mismatch"
    PENDING = "Pending"


def root_from_proof(record: Record) -> bytes | None:
    """The day's root as this record's current fields, salt and Merkle proof give it, or None if
    they can't give one."""
    try:
        proof = record.merkle_proof
        leaf = leaf_hash(bytes.fromhex(compute_fingerprint(record, record.salt)))
        path = [bytes.fromhex(h.removeprefix("0x")) for h in proof["path"]]
        return root_from_path(proof["index"], proof["size"], leaf, path)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


# UC010, REQ_F402
def check_record(record: Record, contract: SealContract) -> str:
    """Recomputes the record's fingerprint from its current fields and salt, rebuilds the root
    from its Merkle proof and compares it with the root on the contract.

    The stored fingerprint is never trusted: an edit to the record's fields, its salt, its
    fingerprint or its proof all end in Mismatch.
    """
    seal = record.seal
    if record.status != Record.Status.SEALED or seal is None or seal.status != Seal.Status.CONFIRMED:
        return Verdict.PENDING
    rebuilt = root_from_proof(record)
    if rebuilt is None:
        return Verdict.MISMATCH
    # A seal this job made always names its contract. One without (seed_demo's stand-in seal) has
    # nothing on-chain behind it, so it can never be Verified.
    if not seal.contract_address:
        return Verdict.MISMATCH
    stored = contract.at(seal.contract_address).root_of(seal.seal_date)
    return Verdict.VERIFIED if stored == rebuilt else Verdict.MISMATCH
