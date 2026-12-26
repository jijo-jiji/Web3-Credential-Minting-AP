"""The sealing contract on Ethereum Sepolia (SRS Table 7), through web3.py.

Settings come from the server's environment (core/settings.py) and stay configurable, because
Sepolia may be replaced. The sealer's private key is read from the environment only and never
logged or stored anywhere else (REQ_NF05).
"""

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from django.conf import settings
from web3 import Web3

ABI_PATH = Path(settings.BASE_DIR) / "contracts" / "abi" / "ImmutalSeal.json"
ZERO_ROOT = b"\x00" * 32


class ChainError(Exception):
    """The chain could not be reached, or a transaction failed. Worth retrying (REQ_F303)."""


class ChainNotConfigured(Exception):
    """A chain setting is missing. Retrying won't help until it is set."""


def day_number(day: date) -> int:
    """The contract's form of a Malaysia date: YYYYMMDD as a number, for example 20270301."""
    return day.year * 10000 + day.month * 100 + day.day


@dataclass(frozen=True)
class SealReceipt:
    tx_hash: str  # 0x and 64 hex digits
    block_number: int


class SealContract:
    """sealDay and rootOf on the deployed sealing contract."""

    def __init__(self, w3: Web3, address: str, sealer_key: str | None = None,
                 chain_id: int | None = None, receipt_timeout: int = 180):
        self.w3 = w3
        self.contract = w3.eth.contract(
            address=Web3.to_checksum_address(address), abi=json.loads(ABI_PATH.read_text())
        )
        self._sealer = w3.eth.account.from_key(sealer_key) if sealer_key else None
        self.chain_id = chain_id
        self.receipt_timeout = receipt_timeout

    @property
    def address(self) -> str:
        return self.contract.address

    @classmethod
    def from_settings(cls) -> "SealContract":
        missing = [name for name in ("SEPOLIA_RPC_URL", "SEAL_CONTRACT_ADDRESS", "SEALER_PRIVATE_KEY")
                   if not getattr(settings, name, "")]
        if missing:
            raise ChainNotConfigured(f"set {', '.join(missing)} in the server's environment")
        w3 = Web3(Web3.HTTPProvider(settings.SEPOLIA_RPC_URL, request_kwargs={"timeout": 30}))
        return cls(w3, settings.SEAL_CONTRACT_ADDRESS, settings.SEALER_PRIVATE_KEY, settings.CHAIN_ID)

    @classmethod
    def reader_from_settings(cls) -> "SealContract":
        """A read-only connection for verification (UC010): no sealer key needed."""
        missing = [name for name in ("SEPOLIA_RPC_URL", "SEAL_CONTRACT_ADDRESS") if not getattr(settings, name, "")]
        if missing:
            raise ChainNotConfigured(f"set {', '.join(missing)} in the server's environment")
        w3 = Web3(Web3.HTTPProvider(settings.SEPOLIA_RPC_URL, request_kwargs={"timeout": 10}))
        return cls(w3, settings.SEAL_CONTRACT_ADDRESS, chain_id=settings.CHAIN_ID)

    def root_of(self, day: date) -> bytes:
        """The stored root of a day, or 32 zero bytes if it isn't sealed (read-only, no gas)."""
        try:
            return bytes(self.contract.functions.rootOf(day_number(day)).call())
        except Exception as err:  # noqa: BLE001 - any RPC failure is a chain error
            raise ChainError(f"could not read the root of {day}: {_short(err)}") from err

    def send_seal(self, day: date, root: bytes) -> str:
        """Sends sealDay(day, root), signed by the sealer wallet. Returns the transaction hash
        without waiting, so the caller can save it before anything else can go wrong."""
        if self._sealer is None:
            raise ChainNotConfigured("no sealer key: set SEALER_PRIVATE_KEY")
        try:
            tx = self.contract.functions.sealDay(day_number(day), root).build_transaction({
                "from": self._sealer.address,
                "nonce": self.w3.eth.get_transaction_count(self._sealer.address, "pending"),
                "chainId": self.chain_id or self.w3.eth.chain_id,
            })
            signed = self._sealer.sign_transaction(tx)
            return self.w3.eth.send_raw_transaction(signed.raw_transaction).to_0x_hex()
        except Exception as err:  # noqa: BLE001 - a revert in the gas estimate, or an RPC failure
            raise ChainError(f"sealDay for {day} could not be sent: {_short(err)}") from err

    def wait_for(self, tx_hash: str) -> SealReceipt:
        """Waits until the transaction is in a block (SCN-8 step 4)."""
        try:
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash, timeout=self.receipt_timeout)
        except Exception as err:  # noqa: BLE001 - a timeout or an RPC failure
            raise ChainError(f"no receipt for {tx_hash} yet: {_short(err)}") from err
        if receipt.status != 1:
            raise ChainError(f"transaction {tx_hash} was reverted")
        return SealReceipt(tx_hash, receipt.blockNumber)

    def at(self, address: str) -> "SealContract":
        """The same chain connection, for a contract at another address (an older deployment)."""
        if Web3.to_checksum_address(address) == self.address:
            return self
        return SealContract(self.w3, address, chain_id=self.chain_id)


# keccak("AccessControlUnauthorizedAccount(address,bytes32)")[:4], OpenZeppelin's revert for a
# wallet without the role. Nodes return it as data, not as a message.
_UNAUTHORISED = bytes.fromhex("e2517d3f")


def _short(err: Exception) -> str:
    """An error's message, cut short. Never includes the key: web3 errors don't carry it."""
    data = getattr(err, "data", None) or (err.args[0] if err.args else None)
    raw = data if isinstance(data, bytes) else str(data or "")
    if (isinstance(raw, bytes) and _UNAUTHORISED in raw) or (isinstance(raw, str) and "0xe2517d3f" in raw) \
            or repr(_UNAUTHORISED)[2:-1] in str(err):
        return "the sealer wallet doesn't have SEALER_ROLE on this contract (TC008.3)"
    text = str(err) or type(err).__name__
    return text if len(text) <= 300 else text[:300] + "…"
