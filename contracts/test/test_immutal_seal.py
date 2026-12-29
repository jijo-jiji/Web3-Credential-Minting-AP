"""
Tests for the sealing contract (UC008, REQ_F304, SRS Table 7), on an in-memory chain.

    cd contracts && npm install && npm run compile
    pip install -r requirements-dev.txt
    python -m unittest discover -s test

TC008.3 is the acceptance test on Sepolia with Remix and MetaMask; these tests check the
same behaviour before deployment.
"""

import json
import unittest
from pathlib import Path

from eth_tester.exceptions import TransactionFailed
from web3 import Web3
from web3.exceptions import ContractLogicError

BUILD = Path(__file__).resolve().parent.parent / "build" / "ImmutalSeal.json"
SEALER_ROLE = Web3.keccak(text="SEALER_ROLE")
ADMIN_ROLE = b"\x00" * 32
ROOT_A = Web3.keccak(text="day one")
ROOT_B = Web3.keccak(text="day one, rewritten")
DAY = 20270301
# OpenZeppelin reverts with a custom error, which eth-tester reports as raw bytes: match its
# 4-byte selector, keccak("AccessControlUnauthorizedAccount(address,bytes32)")[:4].
UNAUTHORISED = bytes(Web3.keccak(text="AccessControlUnauthorizedAccount(address,bytes32)")[:4])


class ImmutalSealTests(unittest.TestCase):
    def setUp(self):
        self.w3 = Web3(Web3.EthereumTesterProvider())
        self.admin, self.sealer, self.stranger = self.w3.eth.accounts[:3]
        build = json.loads(BUILD.read_text())
        factory = self.w3.eth.contract(abi=build["abi"], bytecode=build["bytecode"])
        tx = factory.constructor(self.admin, self.sealer).transact({"from": self.admin})
        address = self.w3.eth.wait_for_transaction_receipt(tx).contractAddress
        self.seal = self.w3.eth.contract(address=address, abi=build["abi"])

    def seal_day(self, day, root, sender=None):
        tx = self.seal.functions.sealDay(day, root).transact({"from": sender or self.sealer})
        return self.w3.eth.wait_for_transaction_receipt(tx)

    def assert_reverts(self, call, reason=None):
        with self.assertRaises((ContractLogicError, TransactionFailed)) as ctx:
            call()
        if reason == UNAUTHORISED:
            self.assertIn(repr(UNAUTHORISED)[2:-1], str(ctx.exception))
        elif reason:
            self.assertIn(reason, str(ctx.exception))

    # REQ_F302: the sealer stores a day's root, anyone reads it back.
    def test_sealer_stores_root_and_anyone_reads_it(self):
        receipt = self.seal_day(DAY, ROOT_A)
        self.assertEqual(receipt.status, 1)
        self.assertEqual(self.seal.functions.rootOf(DAY).call({"from": self.stranger}), ROOT_A)

    def test_unsealed_day_reads_zero(self):
        self.assertEqual(self.seal.functions.rootOf(20270302).call(), ADMIN_ROLE)

    def test_event_names_day_root_and_sealer(self):
        receipt = self.seal_day(DAY, ROOT_A)
        (event,) = self.seal.events.DaySealed().process_receipt(receipt)
        self.assertEqual(event.args.day, DAY)
        self.assertEqual(event.args.root, ROOT_A)
        self.assertEqual(event.args.sealer, self.sealer)

    # TC008.3 step 1: a wallet without the sealer role is refused and nothing is stored.
    def test_wallet_without_sealer_role_is_refused(self):
        for sender in (self.stranger, self.admin):
            with self.subTest(sender=sender):
                self.assert_reverts(lambda: self.seal_day(20270308, ROOT_A, sender), UNAUTHORISED)
        self.assertEqual(self.seal.functions.rootOf(20270308).call(), ADMIN_ROLE)

    # TC008.3 step 2: a sealed date can never be overwritten, not even by the sealer.
    def test_sealed_date_cannot_be_overwritten(self):
        self.seal_day(DAY, ROOT_A)
        self.assert_reverts(lambda: self.seal_day(DAY, ROOT_B), "Date already sealed")
        self.assert_reverts(lambda: self.seal_day(DAY, ROOT_A), "Date already sealed")
        self.assertEqual(self.seal.functions.rootOf(DAY).call(), ROOT_A)

    def test_zero_root_is_refused(self):
        self.assert_reverts(lambda: self.seal_day(DAY, b"\x00" * 32), "Root is zero")

    def test_days_are_independent(self):
        self.seal_day(DAY, ROOT_A)
        self.seal_day(20270302, ROOT_B)
        self.assertEqual(self.seal.functions.rootOf(DAY).call(), ROOT_A)
        self.assertEqual(self.seal.functions.rootOf(20270302).call(), ROOT_B)

    # SRS Table 7: the admin replaces the server wallet with grantRole and revokeRole.
    def test_admin_can_replace_the_sealer_wallet(self):
        new_sealer = self.w3.eth.accounts[3]
        for call in (self.seal.functions.grantRole(SEALER_ROLE, new_sealer),
                     self.seal.functions.revokeRole(SEALER_ROLE, self.sealer)):
            self.w3.eth.wait_for_transaction_receipt(call.transact({"from": self.admin}))
        self.assert_reverts(lambda: self.seal_day(DAY, ROOT_A, self.sealer), UNAUTHORISED)
        self.assertEqual(self.seal_day(DAY, ROOT_A, new_sealer).status, 1)

    def test_only_admin_can_grant_the_sealer_role(self):
        self.assert_reverts(lambda: self.seal.functions.grantRole(SEALER_ROLE, self.stranger)
                            .transact({"from": self.sealer}), UNAUTHORISED)

    def test_roles_after_deployment(self):
        has = self.seal.functions.hasRole
        self.assertTrue(has(ADMIN_ROLE, self.admin).call())
        self.assertTrue(has(SEALER_ROLE, self.sealer).call())
        self.assertFalse(has(SEALER_ROLE, self.admin).call())
        self.assertFalse(has(ADMIN_ROLE, self.sealer).call())

    def test_constructor_refuses_zero_addresses(self):
        build = json.loads(BUILD.read_text())
        factory = self.w3.eth.contract(abi=build["abi"], bytecode=build["bytecode"])
        zero = "0x" + "00" * 20
        self.assert_reverts(lambda: factory.constructor(zero, self.sealer).transact({"from": self.admin}), "Admin is zero")
        self.assert_reverts(lambda: factory.constructor(self.admin, zero).transact({"from": self.admin}), "Sealer is zero")


if __name__ == "__main__":
    unittest.main()
