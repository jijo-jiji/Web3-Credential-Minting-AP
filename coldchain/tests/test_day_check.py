"""check_day: a record deleted after its day was sealed is detected (objective 1)."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest import mock, skipUnless

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from coldchain import sealing
from coldchain.chain import ChainError
from coldchain.day_check import DayCheck, check_day
from coldchain.fingerprints import give_fingerprints
from coldchain.models import Record, Seal
from coldchain.merkle import leaf_hash, root_and_paths
from coldchain.tests.test_sealing import (
    DAY, HAVE_ETH_TESTER, DeployedContractTestCase, FakeContract, SealTestCase,
)
from coldchain.verification import record_code


class DayCheckTests(SealTestCase):
    def check(self, day=DAY):
        return check_day(day, self.contract)

    def positions(self, check):
        return [(gap.first, gap.last) for gap in check.missing]

    def test_an_untouched_day_is_complete_whatever_its_size(self):
        for n in range(1, 18):
            day = DAY + timedelta(days=n)
            self.add_readings(n, day, start=n * 1000)
            self.seal(day)
            with self.subTest(records=n):
                check = self.check(day)
                self.assertEqual((check.result, check.found, check.missing, check.changed),
                                 (DayCheck.COMPLETE, n, [], []))

    def test_every_single_deletion_is_found_at_its_position(self):
        self.add_readings(5, DAY)
        self.add_readings(3, DAY, self.room_m, self.ins)
        self.seal()
        for record in list(Record.objects.order_by("id")):
            index = record.merkle_proof["index"]
            with self.subTest(index=index):
                Record.objects.filter(pk=record.pk).delete()
                check = self.check()
                self.assertEqual(check.result, DayCheck.INCOMPLETE)
                self.assertEqual((check.expected, check.found, check.missing_count), (8, 7, 1))
                self.assertEqual(self.positions(check), [(index, index)])
                self.assertEqual(check.changed, [])
                record.save(force_insert=True)
                self.assertEqual(self.check().result, DayCheck.COMPLETE)

    def test_several_deletions_are_grouped(self):
        records = self.add_readings(9, DAY)
        self.seal()
        Record.objects.filter(pk__in=[records[i].pk for i in (0, 3, 4, 8)]).delete()
        check = self.check()
        self.assertEqual(self.positions(check), [(0, 0), (3, 4), (8, 8)])
        self.assertEqual((check.missing[1].before.pk, check.missing[1].after.pk), (records[2].pk, records[5].pk))

    def test_a_changed_record_is_told_apart_from_a_missing_one(self):
        records = self.add_readings(6, DAY)
        self.seal()
        Record.objects.filter(pk=records[1].pk).update(temperature_c=Decimal("4.0"))
        Record.objects.filter(pk=records[4].pk).delete()
        check = self.check()
        self.assertEqual(check.result, DayCheck.INCOMPLETE)
        self.assertEqual([r.pk for r in check.changed], [records[1].pk])
        self.assertEqual(self.positions(check), [(4, 4)])

    def test_covering_up_a_deletion_in_the_database_still_fails(self):
        # The insider rebuilds the seal, the proofs and the counts for the records that are left.
        records = self.add_readings(5, DAY)
        self.seal()
        Record.objects.filter(pk=records[2].pk).delete()
        left = list(Record.objects.order_by("id"))
        give_fingerprints(left)
        root, paths = root_and_paths([leaf_hash(bytes.fromhex(r.fingerprint)) for r in left])
        for i, (record, path) in enumerate(zip(left, paths)):
            record.merkle_proof = {"index": i, "size": 4, "path": ["0x" + h.hex() for h in path]}
            record.save()
        Seal.objects.update(merkle_root="0x" + root.hex(), record_count=4)
        check = self.check()
        self.assertEqual(check.result, DayCheck.INCOMPLETE)
        self.assertEqual(len(check.changed), 4)

    def test_deleting_the_last_record_and_lowering_the_counts_still_fails(self):
        records = self.add_readings(4, DAY)
        self.seal()
        Record.objects.filter(pk=records[3].pk).delete()
        for record in Record.objects.all():
            record.merkle_proof["size"] = 3
            record.save()
        Seal.objects.update(record_count=3)
        self.assertEqual(self.check().result, DayCheck.INCOMPLETE)

    def test_an_added_record_fails(self):
        self.add_readings(3, DAY)
        seal = self.seal()
        (extra,) = self.add_readings(1, DAY, start=50)
        Record.objects.filter(pk=extra.pk).update(
            seal=seal, status=Record.Status.SEALED, merkle_proof={"index": 3, "size": 4, "path": []})
        check = self.check()
        self.assertEqual(check.result, DayCheck.INCOMPLETE)
        self.assertEqual([r.pk for r in check.changed], [extra.pk])

    def test_damaged_proofs_and_salts_fail_without_crashing(self):
        for change in ({"merkle_proof": None}, {"merkle_proof": []}, {"merkle_proof": {"index": "0"}},
                       {"merkle_proof": {"index": 0, "size": 3, "path": [7]}}, {"salt": "zz"}, {"salt": ""}):
            day = DAY + timedelta(days=Seal.objects.count())
            (first, *_) = self.add_readings(3, day, start=1000 * Seal.objects.count())
            self.seal(day)
            Record.objects.filter(pk=first.pk).update(**change)
            with self.subTest(change=change):
                check = self.check(day)
                # The root needs positions and fields, not paths: a lost path alone loses no record.
                self.assertIn(check.result, (DayCheck.COMPLETE, DayCheck.INCOMPLETE))
                if "salt" in change:
                    self.assertEqual([r.pk for r in check.changed], [first.pk])

    def test_every_record_or_the_seal_itself_deleted(self):
        self.add_readings(3, DAY)
        self.seal()
        Record.objects.all().delete()
        check = self.check()
        self.assertEqual((check.result, check.missing_count), (DayCheck.INCOMPLETE, 3))
        Seal.objects.all().delete()
        check = self.check()
        self.assertEqual((check.result, check.seal), (DayCheck.INCOMPLETE, None))

    def test_a_seal_relabelled_as_no_records_fails(self):
        self.add_readings(3, DAY)
        self.seal()
        Record.objects.all().delete()
        Seal.objects.update(status=Seal.Status.NO_RECORDS, record_count=0)
        self.assertEqual(self.check().result, DayCheck.INCOMPLETE)

    def test_a_day_that_was_never_sealed_and_one_left_unfinished(self):
        self.assertEqual(self.check().result, DayCheck.NOT_SEALED)
        self.add_readings(3, DAY)
        with mock.patch.object(sealing, "_confirm", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.seal()
        self.assertEqual(self.check().result, DayCheck.UNFINISHED)
        self.seal()
        self.assertEqual(self.check().result, DayCheck.COMPLETE)

    def test_records_waiting_for_the_next_seal_dont_count(self):
        self.add_readings(3, DAY)
        self.seal()
        self.add_readings(2, DAY + timedelta(days=1), start=10)
        self.assertEqual(self.check().result, DayCheck.COMPLETE)


class CommandTestCase(SealTestCase):
    def run_command(self, *args):
        out, error = StringIO(), None
        with mock.patch("coldchain.management.commands.check_day.SealContract.reader_from_settings",
                        return_value=self.contract):
            try:
                call_command("check_day", *args, stdout=out, stderr=StringIO())
            except CommandError as err:
                error = str(err)
        return out.getvalue(), error


class CheckDayCommandTests(CommandTestCase):
    def test_complete_then_a_deletion_is_reported(self):
        records = self.add_readings(6, DAY)
        self.seal()
        out, error = self.run_command("--date", "2027-03-01")
        self.assertIn("Day 2027-03-01: Complete. All 6 records", out)
        self.assertIsNone(error)

        Record.objects.filter(pk=records[2].pk).delete()
        out, error = self.run_command("--date", "2027-03-01")
        self.assertIn("INCOMPLETE", out)
        self.assertIn("Sealed: 6. Still here: 5. Missing: 1. Changed: 0.", out)
        self.assertIn(f"Missing record 3 of 6 (after {record_code(records[1])}, before {record_code(records[3])})", out)
        self.assertEqual(error, "Day 2027-03-01 is not complete.")

    def test_long_lists_are_cut_short(self):
        self.add_readings(30, DAY)
        self.seal()
        Record.objects.update(temperature_c=Decimal("4.0"))
        out, _ = self.run_command("--date", "2027-03-01")
        self.assertIn("Changed: 30.", out)
        self.assertIn("more changed records", out)

    def test_default_date_and_errors(self):
        with mock.patch("coldchain.management.commands.check_day.malaysia_today", return_value=DAY + timedelta(days=1)):
            _, error = self.run_command()
        self.assertIn("Day 2027-03-01: Not sealed.", error)
        with mock.patch.object(self.contract, "root_of", side_effect=ChainError("RPC down")):
            out, error = self.run_command("--date", "2027-03-01")
        self.assertEqual((out, error), ("", "Day 2027-03-01 wasn't checked: RPC down"))

    @override_settings(SEPOLIA_RPC_URL="", SEAL_CONTRACT_ADDRESS="")
    def test_missing_settings(self):
        with self.assertRaisesMessage(CommandError, "The chain isn't set up"):
            call_command("check_day", "--date", "2027-03-01", stdout=StringIO())


class OtherContractTests(CommandTestCase):
    def test_a_seal_pointed_at_another_contract_is_warned_about(self):
        records = self.add_readings(4, DAY)
        self.seal()
        # The insider deletes a record and seals the rest on a contract of their own.
        Record.objects.filter(pk=records[1].pk).delete()
        left = list(Record.objects.order_by("id"))
        theirs = FakeContract()
        theirs.address = "0x" + "ee" * 20
        root, _ = root_and_paths([leaf_hash(bytes.fromhex(r.fingerprint)) for r in left])
        theirs.roots[DAY] = root
        Seal.objects.update(contract_address=theirs.address)
        with mock.patch.object(self.contract, "at", return_value=theirs):
            out, _ = self.run_command("--date", "2027-03-01")
        self.assertIn(f"WARN The seal names {theirs.address}", out)


@skipUnless(HAVE_ETH_TESTER, "pip install -r contracts/requirements-dev.txt to run the real-chain tests")
class RealChainDayCheckTests(DeployedContractTestCase):
    def test_deletion_is_detected_against_the_real_contract(self):
        records = self.add_readings(9, DAY)
        self.seal()
        self.assertEqual(check_day(DAY, self.contract).result, DayCheck.COMPLETE)
        Record.objects.filter(pk=records[8].pk).delete()
        check = check_day(DAY, self.contract)
        self.assertEqual((check.result, check.missing_count), (DayCheck.INCOMPLETE, 1))
