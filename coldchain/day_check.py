"""Is a sealed day still complete? (objective 1: detect any later edit or deletion)

Verifying one record (UC010) can't show that another was deleted: a deleted record is simply not
found. This check rebuilds the whole day's Merkle root from the records still in the database and
compares it with the root on the contract. The two are equal only if every record sealed that day
is still there and unchanged.

That comparison alone decides the result. The positions and counts that say which records are
missing come from the database, so someone who can delete records could falsify them too: they
help find a gap, but never turn a failed check into a passed one.

The seal's contract address comes from the database too. It is followed, because an older day may
have been sealed on an earlier deployment, but `other_contract` says so: pointing a seal at a
contract of their own would be a way to hide a deletion.
"""

from dataclasses import dataclass, field
from datetime import date

from .chain import ZERO_ROOT, SealContract
from .fingerprints import compute_fingerprint
from .merkle import leaf_hash, tree_root
from .models import Record, Seal
from .sealing import root_from_proof


@dataclass
class DayCheck:
    COMPLETE = "Complete"
    INCOMPLETE = "Incomplete"  # doesn't match the seal: records missing, changed or added
    NOT_SEALED = "Not sealed"  # no root on the contract, so there is nothing to compare with
    UNFINISHED = "Unfinished"  # on the contract, but seal_day stopped before confirming it here

    result: str
    seal: Seal | None
    contract_address: str
    expected: int = 0  # records the day should have, as far as the database still says
    found: int = 0
    other_contract: bool = False  # the seal names another contract than the configured one
    missing: list["Gap"] = field(default_factory=list)
    changed: list[Record] = field(default_factory=list)

    @property
    def missing_count(self) -> int:
        return sum(gap.last - gap.first + 1 for gap in self.missing)


@dataclass
class Gap:
    """A run of missing positions in the day's tree, counted from 0, and the records around it."""

    first: int
    last: int
    before: Record | None
    after: Record | None


def check_day(day: date, contract: SealContract) -> DayCheck:
    """Read-only: changes nothing in the database and sends no transaction."""
    seal = Seal.objects.filter(seal_date=day).first()
    configured = contract.address
    if seal and seal.contract_address:
        contract = contract.at(seal.contract_address)
    stored = contract.root_of(day)
    records = list(Record.objects.filter(seal=seal).select_related("logger", "product").order_by("id")) if seal else []
    check = DayCheck(DayCheck.INCOMPLETE, seal, contract.address, found=len(records),
                     other_contract=contract.address != configured)

    if stored == ZERO_ROOT:
        check.result = DayCheck.NOT_SEALED
        return check
    if (seal and not records and seal.status in (Seal.Status.PENDING, Seal.Status.FAILED)
            and seal.merkle_root == "0x" + stored.hex()):
        check.result = DayCheck.UNFINISHED
        return check

    # In the order they were sealed. A wrong position only makes the roots differ.
    records.sort(key=lambda record: (_proof_number(record, "index"), record.pk))
    try:
        leaves = [leaf_hash(bytes.fromhex(compute_fingerprint(record, record.salt))) for record in records]
    except ValueError:  # a field or salt that no sealed record could have
        leaves = []
    if leaves and tree_root(leaves) == stored:
        check.result = DayCheck.COMPLETE
        check.expected = len(records)
        return check

    # What went wrong: a record whose own proof still leads to the root is unchanged, and the
    # positions nobody holds are the missing records.
    check.changed = [record for record in records if root_from_proof(record) != stored]
    at = {_proof_number(record, "index"): record for record in records}
    check.expected = max([seal.record_count if seal else 0, *(_proof_number(r, "size") for r in records)])
    check.missing = _gaps(at, check.expected)
    return check


def _proof_number(record: Record, name: str) -> int:
    """The record's position ("index") or its day's record count ("size"); -1 if it's damaged."""
    proof = record.merkle_proof
    value = proof.get(name) if isinstance(proof, dict) else None
    return value if type(value) is int else -1


def _gaps(at: dict[int, Record], expected: int) -> list[Gap]:
    """The runs of positions below `expected` that no record holds."""
    held = sorted(i for i in at if 0 <= i < expected)
    gaps, previous = [], -1
    for i in [*held, expected]:
        if i - previous > 1:
            gaps.append(Gap(previous + 1, i - 1, at.get(previous) if previous >= 0 else None,
                            at.get(i) if i < expected else None))
        previous = i
    return gaps
