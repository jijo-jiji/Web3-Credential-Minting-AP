"""UC008 daily seal (REQ_F301 to REQ_F303, TC008.1, TC008.2) and the record check (REQ_F402).

FakeContract stands in for the chain where a test needs it to fail in a particular way.
RealChainTests deploys the real compiled contract (contracts/build) on an in-memory Ethereum
chain; they need `pip install -r contracts/requirements-dev.txt`.
"""

import json
from datetime import date, timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock, skipUnless

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from coldchain import sealing
from coldchain.chain import ZERO_ROOT, ChainError, ChainNotConfigured, SealReceipt
from coldchain.dates import malaysia_time
from coldchain.fingerprints import give_fingerprints
from coldchain.models import Company, DataLogger, Product, Record, Seal
from coldchain.sealing import Verdict, check_record, seal_day

try:
    import eth_tester  # noqa: F401
    HAVE_ETH_TESTER = True
except ImportError:
    HAVE_ETH_TESTER = False

DAY = date(2027, 3, 1)
ADDRESS = "0x" + "ab" * 20


class FakeContract:
    """The sealing contract's behaviour (SRS Table 7), with switches for failures."""

    def __init__(self):
        self.roots: dict[date, bytes] = {}
        self.sent: list[tuple[date, bytes]] = []
        self.fail_sends = 0  # how many of the next sends fail
        self.lose_receipts = 0  # sends that get mined, but whose receipt times out
        self.address = ADDRESS

    def at(self, address):
        return self

    def root_of(self, day):
        return self.roots.get(day, ZERO_ROOT)

    def send_seal(self, day, root):
        if self.fail_sends:
            self.fail_sends -= 1
            raise ChainError("RPC provider unreachable")
        if self.roots.get(day, ZERO_ROOT) != ZERO_ROOT:
            raise ChainError("execution reverted: Date already sealed")
        self.roots[day] = root
        self.sent.append((day, root))
        return f"0x{len(self.sent):064x}"

    def wait_for(self, tx_hash):
        if self.lose_receipts:
            self.lose_receipts -= 1
            raise ChainError("no receipt yet")
        return SealReceipt(tx_hash, 1000 + int(tx_hash, 16))


class SealTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.coldlink = Company.objects.create(name="ColdLink Logistics Sdn Bhd")
        cls.medichill = Company.objects.create(name="MediChill Sdn Bhd")
        cls.hbv = Product.objects.create(company=cls.coldlink, code="HBV-01", name="Hepatitis B vaccine")
        cls.ins = Product.objects.create(company=cls.medichill, code="INS-01", name="Insulin")
        cls.room_a = DataLogger.objects.create(company=cls.coldlink, code="LT-0001", location="Cold Room A")
        cls.room_m = DataLogger.objects.create(company=cls.medichill, code="MC-0001", location="Freezer 1")

    def setUp(self):
        self.contract = FakeContract()
        self.slept = []

    def add_readings(self, count, saved_day, logger=None, product=None, fingerprint=True, start=0):
        logger, product = logger or self.room_a, product or self.hbv
        records = [
            Record(company=logger.company, product=product, logger=logger,
                   recorded_at=malaysia_time(saved_day, 8) + timedelta(minutes=10 * (start + i)),
                   temperature_c=Decimal("4.5") + Decimal(i % 7) / 10, location=logger.location,
                   created_at=malaysia_time(saved_day, 17, 30))
            for i in range(count)
        ]
        if fingerprint:
            give_fingerprints(records)
        return Record.objects.bulk_create(records)

    def seal(self, day=DAY, **kwargs):
        kwargs.setdefault("retries", 3)
        kwargs.setdefault("retry_delay", 600)
        return seal_day(day, self.contract, sleep=self.slept.append, **kwargs)


class DailySealTests(SealTestCase):
    # TC008.1
    def test_seals_every_companys_records_of_the_day(self):
        self.add_readings(5, DAY)
        self.add_readings(3, DAY, self.room_m, self.ins)
        seal = self.seal()

        self.assertEqual(seal.status, Seal.Status.CONFIRMED)
        self.assertEqual(seal.record_count, 8)
        self.assertEqual(seal.contract_address, ADDRESS)
        self.assertEqual(seal.tx_hash, "0x" + "0" * 63 + "1")
        self.assertEqual(seal.block_no, 1001)
        self.assertEqual(self.contract.sent, [(DAY, bytes.fromhex(seal.merkle_root[2:]))])
        records = Record.objects.all()
        self.assertTrue(all(r.status == Record.Status.SEALED and r.seal_id == seal.pk for r in records))
        self.assertEqual(sorted(r.merkle_proof["index"] for r in records), list(range(8)))
        for record in records:
            self.assertEqual(check_record(record, self.contract), Verdict.VERIFIED)

    def test_demo_story_an_edited_reading_is_a_mismatch(self):
        # FYP1 demo: set one reading to 4.0 °C in the database after the seal.
        self.add_readings(6, DAY)
        self.seal()
        record = Record.objects.first()
        Record.objects.filter(pk=record.pk).update(temperature_c=Decimal("4.0"))
        record.refresh_from_db()
        self.assertEqual(check_record(record, self.contract), Verdict.MISMATCH)
        # Re-fingerprinting the edited record doesn't help: the proof still leads elsewhere.
        give_fingerprints([record])
        self.assertEqual(check_record(record, self.contract), Verdict.MISMATCH)
        other = Record.objects.exclude(pk=record.pk).first()
        self.assertEqual(check_record(other, self.contract), Verdict.VERIFIED)

    def test_edited_proof_or_salt_is_a_mismatch(self):
        self.add_readings(4, DAY)
        self.seal()
        for change in ({"salt": "00" * 16}, {"merkle_proof": {"index": 1, "size": 4, "path": []}},
                       {"merkle_proof": None}):
            record = Record.objects.first()
            for field, value in change.items():
                setattr(record, field, value)
            with self.subTest(change=change):
                self.assertEqual(check_record(record, self.contract), Verdict.MISMATCH)

    def test_unsealed_record_is_pending(self):
        (record,) = self.add_readings(1, DAY)
        self.assertEqual(check_record(record, self.contract), Verdict.PENDING)

    def test_records_saved_after_the_day_wait_for_the_next_seal(self):
        self.add_readings(2, DAY)
        later = self.add_readings(2, DAY + timedelta(days=1), start=10)
        self.assertEqual(self.seal().record_count, 2)
        for record in later:
            record.refresh_from_db()
            self.assertEqual(record.status, Record.Status.PENDING_SEAL)
        self.assertEqual(self.seal(DAY + timedelta(days=1)).record_count, 2)

    def test_day_without_records_sends_nothing(self):
        # SCN-8 A1
        seal = self.seal()
        self.assertEqual(seal.status, Seal.Status.NO_RECORDS)
        self.assertEqual(self.contract.sent, [])

    def test_running_again_sends_no_second_transaction(self):
        self.add_readings(3, DAY)
        first = self.seal()
        again = self.seal()
        self.assertEqual(again.pk, first.pk)
        self.assertEqual(len(self.contract.sent), 1)

    def test_records_saved_without_a_fingerprint_get_one_before_sealing(self):
        self.add_readings(3, DAY, fingerprint=False)
        self.seal()
        for record in Record.objects.all():
            self.assertEqual(len(record.fingerprint), 64)
            self.assertEqual(check_record(record, self.contract), Verdict.VERIFIED)


class SealFailureTests(SealTestCase):
    # TC008.2, REQ_F303
    def test_retries_three_times_ten_minutes_apart_then_fails(self):
        self.add_readings(3, DAY)
        self.contract.fail_sends = 10
        seal = self.seal()
        self.assertEqual(seal.status, Seal.Status.FAILED)
        self.assertEqual(seal.attempts, 4)
        self.assertEqual(self.slept, [600, 600, 600])
        self.assertIn("Failed after 4 tries", seal.error)
        self.assertIn("RPC provider unreachable", seal.error)
        self.assertFalse(Record.objects.exclude(status=Record.Status.PENDING_SEAL).exists())

    def test_a_retry_that_works_confirms_the_seal(self):
        self.add_readings(3, DAY)
        self.contract.fail_sends = 2
        seal = self.seal()
        self.assertEqual(seal.status, Seal.Status.CONFIRMED)
        self.assertEqual(seal.attempts, 3)
        self.assertEqual(len(self.slept), 2)

    def test_failed_records_go_into_the_next_seal(self):
        self.add_readings(3, DAY)
        self.contract.fail_sends = 4
        self.seal()
        self.add_readings(2, DAY + timedelta(days=1), start=10)
        next_seal = self.seal(DAY + timedelta(days=1))
        self.assertEqual(next_seal.status, Seal.Status.CONFIRMED)
        self.assertEqual(next_seal.record_count, 5)
        # The failed seal stays Failed in the history.
        self.assertEqual(Seal.objects.get(seal_date=DAY).status, Seal.Status.FAILED)
        self.assertEqual(self.seal().status, Seal.Status.FAILED)

    def test_a_late_receipt_is_not_sent_twice(self):
        # The transaction was mined, but waiting for its receipt timed out.
        self.add_readings(3, DAY)
        self.contract.lose_receipts = 1
        seal = self.seal()
        self.assertEqual(seal.status, Seal.Status.CONFIRMED)
        self.assertEqual(len(self.contract.sent), 1)
        self.assertEqual(seal.tx_hash, "0x" + "0" * 63 + "1")

    def test_an_interrupted_run_is_resumed_without_sending_again(self):
        self.add_readings(3, DAY)
        with mock.patch.object(sealing, "_confirm", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.seal()
        self.assertEqual(Seal.objects.get().status, Seal.Status.PENDING)
        self.assertEqual(self.seal().status, Seal.Status.CONFIRMED)
        self.assertEqual(len(self.contract.sent), 1)

    def test_a_different_root_on_the_chain_fails_without_retrying(self):
        self.add_readings(3, DAY)
        self.contract.roots[DAY] = b"\x11" * 32
        seal = self.seal()
        self.assertEqual(seal.status, Seal.Status.FAILED)
        self.assertIn("already holds root", seal.error)
        self.assertEqual(self.slept, [])

    @override_settings(SEPOLIA_RPC_URL="", SEAL_CONTRACT_ADDRESS="", SEALER_PRIVATE_KEY="")
    def test_missing_settings_fail_the_seal_clearly(self):
        self.add_readings(1, DAY)
        with self.assertRaises(ChainNotConfigured):
            seal_day(DAY, retries=0)
        seal = Seal.objects.get()
        self.assertEqual(seal.status, Seal.Status.FAILED)
        self.assertIn("SEPOLIA_RPC_URL", seal.error)
        with self.assertRaises(CommandError):
            call_command("seal_day", "--date", "2027-03-01", stdout=StringIO(), stderr=StringIO())


class DeployedContractTestCase(SealTestCase):
    """A fresh ImmutalSeal from contracts/build on an in-memory chain, with a funded sealer."""

    def setUp(self):
        super().setUp()
        from web3 import Web3

        from coldchain.chain import SealContract

        w3 = Web3(Web3.EthereumTesterProvider())
        admin = w3.eth.accounts[0]
        sealer = w3.eth.account.create()
        w3.eth.send_transaction({"from": admin, "to": sealer.address, "value": w3.to_wei(1, "ether")})
        build = json.loads((settings.BASE_DIR / "contracts" / "build" / "ImmutalSeal.json").read_text())
        factory = w3.eth.contract(abi=build["abi"], bytecode=build["bytecode"])
        receipt = w3.eth.wait_for_transaction_receipt(
            factory.constructor(admin, sealer.address).transact({"from": admin}))
        self.contract = SealContract(w3, receipt.contractAddress, sealer.key.hex())
        self.admin, self.w3 = admin, w3


@skipUnless(HAVE_ETH_TESTER, "pip install -r contracts/requirements-dev.txt to run the real-chain tests")
class RealChainTests(DeployedContractTestCase):
    """The seal job against the compiled ImmutalSeal contract on an in-memory chain."""

    def test_seal_and_verify_on_the_contract(self):
        self.add_readings(9, DAY)
        seal = self.seal()
        self.assertEqual(seal.status, Seal.Status.CONFIRMED)
        self.assertEqual("0x" + self.contract.root_of(DAY).hex(), seal.merkle_root)
        self.assertGreater(seal.block_no, 0)
        records = list(Record.objects.all())
        self.assertTrue(all(check_record(r, self.contract) == Verdict.VERIFIED for r in records))
        Record.objects.filter(pk=records[0].pk).update(temperature_c=Decimal("4.0"))
        records[0].refresh_from_db()
        self.assertEqual(check_record(records[0], self.contract), Verdict.MISMATCH)

    def test_contract_refuses_a_second_seal_for_the_day(self):
        # TC008.3 step 2, through the job's own wallet: the stored root never changes.
        self.add_readings(2, DAY)
        seal = self.seal()
        with self.assertRaisesRegex(ChainError, "Date already sealed"):
            self.contract.send_seal(DAY, b"\x22" * 32)
        self.assertEqual("0x" + self.contract.root_of(DAY).hex(), seal.merkle_root)

    def test_a_wallet_without_the_sealer_role_fails_the_seal(self):
        # TC008.3 step 1: a sealer key without SEALER_ROLE.
        from coldchain.chain import SealContract

        stranger = self.w3.eth.account.create()
        self.w3.eth.send_transaction({"from": self.admin, "to": stranger.address, "value": 10**18})
        self.contract = SealContract(self.w3, self.contract.address, stranger.key.hex())
        self.add_readings(2, DAY)
        seal = self.seal(retries=0)
        self.assertEqual(seal.status, Seal.Status.FAILED)
        self.assertEqual(self.contract.root_of(DAY), ZERO_ROOT)


class SealCommandTests(SealTestCase):
    def test_command_seals_and_reports(self):
        self.add_readings(2, DAY)
        out = StringIO()
        with mock.patch("coldchain.sealing.SealContract.from_settings", return_value=self.contract), \
                mock.patch("coldchain.management.commands.seal_day.malaysia_today", return_value=DAY + timedelta(days=1)):
            call_command("seal_day", stdout=out, stderr=StringIO())
        self.assertIn("Seal 2027-03-01: Confirmed. 2 records", out.getvalue())

    def test_command_refuses_a_future_date(self):
        with mock.patch("coldchain.management.commands.seal_day.malaysia_today", return_value=DAY):
            with self.assertRaises(CommandError):
                call_command("seal_day", "--date", "2027-03-05", stdout=StringIO(), stderr=StringIO())


@skipUnless(HAVE_ETH_TESTER, "pip install -r contracts/requirements-dev.txt to run the real-chain tests")
class ChainCheckTests(DeployedContractTestCase):
    """manage.py check_chain's read-only checks (contracts/README.md step 5)."""

    def run_checks(self, contract):
        from coldchain.chain_check import check_contract

        return {r.text.split(":")[0]: r for r in check_contract(contract, self.w3.eth.chain_id)}

    def test_a_correct_deployment_passes(self):
        results = self.run_checks(self.contract)
        self.assertTrue(all(r.ok for r in results.values()), results)
        self.assertIn("sealer wallet has SEALER_ROLE", results)

    def test_a_low_balance_is_a_warning(self):
        from coldchain.chain_check import LOW_SEALS, SEAL_GAS

        sealer = self.contract._sealer.address
        enough_for_a_few = SEAL_GAS * self.w3.eth.gas_price * (LOW_SEALS // 3)
        # The in-memory chain can't set a balance, so the sealer sends most of its ETH away.
        spare = self.w3.eth.get_balance(sealer) - enough_for_a_few - 21_000 * self.w3.eth.gas_price * 2
        signed = self.contract._sealer.sign_transaction({
            "to": self.admin, "value": spare, "gas": 21_000, "gasPrice": self.w3.eth.gas_price * 2,
            "nonce": self.w3.eth.get_transaction_count(sealer), "chainId": self.w3.eth.chain_id})
        self.w3.eth.wait_for_transaction_receipt(self.w3.eth.send_raw_transaction(signed.raw_transaction))
        balance = next(r for key, r in self.run_checks(self.contract).items() if key.startswith("sealer balance"))
        self.assertFalse(balance.ok)
        self.assertTrue(balance.warning)
        self.assertIn("soon", balance.text)

    def test_wrong_key_wrong_address_and_wrong_network_fail(self):
        from coldchain.chain import SealContract

        stranger = self.w3.eth.account.create()
        results = self.run_checks(SealContract(self.w3, self.contract.address, stranger.key.hex()))
        self.assertFalse(results["sealer wallet doesn't have SEALER_ROLE"].ok)
        balance = next(r for key, r in results.items() if key.startswith("sealer balance 0.0000 ETH"))
        self.assertFalse(balance.ok)
        self.assertFalse(balance.warning)  # not enough for one seal: a failure, not a warning
        self.assertIn("about 0 seals", balance.text)

        from coldchain.chain_check import check_contract

        nowhere = SealContract(self.w3, stranger.address, stranger.key.hex())
        (network, missing) = check_contract(nowhere, 1)
        self.assertFalse(network.ok)
        self.assertIn("no contract at", missing.text)

    def test_the_command_never_prints_the_key(self):
        out = StringIO()
        with override_settings(SEPOLIA_RPC_URL="http://unused", SEAL_CONTRACT_ADDRESS=self.contract.address,
                               SEALER_PRIVATE_KEY=self.contract._sealer.key.hex(), CHAIN_ID=self.w3.eth.chain_id), \
                mock.patch("coldchain.chain.Web3.HTTPProvider", return_value=self.w3.provider):
            call_command("check_chain", stdout=out)
        self.assertIn("Ready to seal.", out.getvalue())
        self.assertNotIn(self.contract._sealer.key.hex().removeprefix("0x"), out.getvalue())

        with override_settings(SEPOLIA_RPC_URL="http://unused", SEAL_CONTRACT_ADDRESS=self.contract.address,
                               SEALER_PRIVATE_KEY="0x1234-not-a-key"), \
                mock.patch("coldchain.chain.Web3.HTTPProvider", return_value=self.w3.provider):
            with self.assertRaisesMessage(CommandError, "SEALER_PRIVATE_KEY isn't a valid private key") as raised:
                call_command("check_chain", stdout=StringIO())
        self.assertNotIn("1234", str(raised.exception))
