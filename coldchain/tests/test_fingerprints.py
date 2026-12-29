"""UC006 fingerprints (REQ_F205, TC006) and the RFC 9162 Merkle tree (UC008)."""

import hashlib
from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase

from coldchain.fingerprints import canonical_fields, compute_fingerprint, fingerprint_matches, give_fingerprints
from coldchain.merkle import leaf_hash, root_and_paths, root_from_path, tree_root
from coldchain.models import Company, DataLogger, Product, Record

SALT = "00112233445566778899aabbccddeeff"


class FingerprintTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.company = Company.objects.create(name="ColdLink Logistics Sdn Bhd")
        cls.product = Product.objects.create(company=cls.company, code="HBV-01", name="Hepatitis B vaccine")
        cls.logger = DataLogger.objects.create(company=cls.company, code="LT-0001", location="Cold Room A")

    def reading(self, **changes):
        fields = dict(company=self.company, product=self.product, logger=self.logger,
                      recorded_at=datetime(2027, 3, 1, 0, 10, tzinfo=dt_timezone.utc),
                      temperature_c=Decimal("4.50"), location="Cold Room A")
        fields.update(changes)
        return Record(**fields)

    def test_canonical_fields_are_fixed_and_in_malaysia_time(self):
        self.assertEqual(
            canonical_fields(self.reading()),
            f'{{"company":{self.company.pk},"location":"Cold Room A","logger":"LT-0001","product":"HBV-01",'
            '"recorded_at":"2027-03-01T08:10:00+08:00","temperature_cC":450,"type":"reading","v":1}',
        )

    def test_fingerprint_is_salted_sha256_of_the_canonical_fields(self):
        record = self.reading()
        expected = hashlib.sha256(bytes.fromhex(SALT) + canonical_fields(record).encode()).hexdigest()
        self.assertEqual(compute_fingerprint(record, SALT), expected)
        self.assertEqual(len(expected), 64)

    def test_the_same_reading_in_another_form_has_the_same_fingerprint(self):
        # 4.5 and 4.50 °C, and the same moment in UTC or Malaysia time, are the same reading.
        a = self.reading()
        b = self.reading(temperature_c=Decimal("4.5"),
                         recorded_at=datetime(2027, 3, 1, 8, 10, tzinfo=dt_timezone(timedelta(hours=8))))
        self.assertEqual(compute_fingerprint(a, SALT), compute_fingerprint(b, SALT))

    def test_any_change_changes_the_fingerprint(self):
        # TC006.2: an edit to a fingerprinted record is detectable.
        original = compute_fingerprint(self.reading(), SALT)
        other_logger = DataLogger.objects.create(company=self.company, code="LT-0002")
        changes = {
            "temperature": {"temperature_c": Decimal("4.51")},
            "time": {"recorded_at": datetime(2027, 3, 1, 0, 10, 1, tzinfo=dt_timezone.utc)},
            "location": {"location": "Cold Room B"},
            "logger": {"logger": other_logger},
            "type": {"record_type": Record.Type.CORRECTION},
        }
        for label, change in changes.items():
            with self.subTest(label):
                self.assertNotEqual(compute_fingerprint(self.reading(**change), SALT), original)
        self.assertNotEqual(compute_fingerprint(self.reading(), "ff" * 16), original)

    def test_identical_readings_get_different_fingerprints(self):
        # SCN-6 A1: every record has its own salt.
        a, b = self.reading(), self.reading()
        give_fingerprints([a, b])
        self.assertNotEqual(a.salt, b.salt)
        self.assertNotEqual(a.fingerprint, b.fingerprint)
        self.assertTrue(fingerprint_matches(a) and fingerprint_matches(b))

    def test_fingerprint_matches_spots_an_edit(self):
        record = self.reading()
        give_fingerprints([record])
        record.temperature_c = Decimal("4.0")
        self.assertFalse(fingerprint_matches(record))

    def test_more_than_two_decimals_is_refused(self):
        # SCN-6 E1: a record that can't be fingerprinted stops its batch.
        with self.assertRaises(ValueError):
            give_fingerprints([self.reading(temperature_c=Decimal("4.505"))])


class MerkleTests(TestCase):
    def test_rfc6962_reference_roots(self):
        # transparency-dev/merkle reference roots for these inputs, sizes 1 to 8.
        inputs = ["", "00", "10", "2021", "3031", "40414243", "5051525354555657", "606162636465666768696a6b6c6d6e6f"]
        roots = [
            "6e340b9cffb37a989ca544e6bb780a2c78901d3fb33738768511a30617afa01d",
            "fac54203e7cc696cf0dfcb42c92a1d9dbaf70ad9e621f4bd8d98662f00e3c125",
            "aeb6bcfe274b70a14fb067a5e5578264db0fa9b51af5e0ba159158f329e06e77",
            "d37ee418976dd95753c1c73862b9398fa2a2cf9b4ff0fdfe8b30cd95209614b7",
            "4e3bbb1f7b478dcfe71fb631631519a3bca12c9aefca1612bfce4c13a86264d4",
            "76e67dadbcdf1e10e1b74ddc608abd2f98dfb16fbce75277b5232a127f2087ef",
            "ddb89be403809e325750d3d263cd78929c2942b7942a34b77e122c9594a74c8c",
            "5dc9da79a70659a9ad559cb701ded9a2ab9d823aad2f4960cfe370eff4604328",
        ]
        leaves = [hashlib.sha256(b"\x00" + bytes.fromhex(i)).digest() for i in inputs]
        for size in range(1, 9):
            self.assertEqual(tree_root(leaves[:size]).hex(), roots[size - 1], f"size {size}")
            root, _ = root_and_paths(leaves[:size])
            self.assertEqual(root.hex(), roots[size - 1], f"size {size}")

    def test_every_path_rebuilds_the_root(self):
        for size in range(1, 40):
            leaves = [leaf_hash(hashlib.sha256(bytes([i])).digest()) for i in range(size)]
            root, paths = root_and_paths(leaves)
            for index, path in enumerate(paths):
                self.assertEqual(root_from_path(index, size, leaves[index], path), root)

    def test_a_proof_does_not_fit_another_leaf(self):
        leaves = [leaf_hash(hashlib.sha256(bytes([i])).digest()) for i in range(7)]
        root, paths = root_and_paths(leaves)
        self.assertNotEqual(root_from_path(2, 7, leaves[3], paths[2]), root)
        self.assertNotEqual(root_from_path(3, 7, leaves[2], paths[2]), root)
        # RFC 9162 proofs don't pin the tree size: this one also checks out as leaf 2 of 8.
        # Only the root goes on-chain (SRS Table 7), so the record count isn't on-chain either.
        self.assertEqual(root_from_path(2, 8, leaves[2], paths[2]), root)
