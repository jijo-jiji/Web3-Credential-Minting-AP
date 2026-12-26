"""UC010 public record verification (REQ_F401, REQ_F402, REQ_F406, REQ_NF13; TC010.1 to TC010.3)."""

from decimal import Decimal
from unittest import mock

from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APIClient

from coldchain.chain import ChainError, ChainNotConfigured
from coldchain.models import Record
from coldchain.tests.test_sealing import DAY, SealTestCase
from coldchain.verification import find_record, record_code


class VerifyRecordTests(SealTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()  # the rate limit counts in the cache
        self.client = APIClient()
        patcher = mock.patch("coldchain.verification.SealContract.reader_from_settings", return_value=self.contract)
        patcher.start()
        self.addCleanup(patcher.stop)

    def verify(self, code):
        return self.client.get(f"/api/v1/verify/records/{code}/")

    def test_record_id_format(self):
        (record,) = self.add_readings(1, DAY)
        self.assertRegex(record_code(record), r"^REC-2027-\d{6}$")
        self.assertEqual(find_record(record_code(record)), record)
        self.assertEqual(find_record(record_code(record).lower()), record)
        self.assertIsNone(find_record(record_code(record).replace("2027", "2026")))

    # TC010.1
    def test_unchanged_sealed_record_is_verified(self):
        records = self.add_readings(3, DAY)
        self.add_readings(2, DAY, self.room_m, self.ins)
        seal = self.seal()
        response = self.verify(record_code(records[0]))
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["result"], "VERIFIED")
        self.assertEqual(body["message"], "VERIFIED: This record has not been changed since it was sealed on 01/03/2027.")
        self.assertEqual(body["seal"]["date"], "2027-03-01")
        self.assertEqual(body["seal"]["merkle_root"], seal.merkle_root)
        self.assertTrue(body["seal"]["tx_url"].endswith(seal.tx_hash))
        self.assertEqual(body["record"]["id"], record_code(records[0]))
        self.assertEqual(body["record"]["logger"], "LT-0001")
        self.assertEqual(body["record"]["recorded_at"], "2027-03-01T08:00:00+08:00")

    def test_answer_holds_only_this_record(self):
        # TC010.1 step 2, REQ_F406: no other record, company or user data.
        records = self.add_readings(2, DAY)
        others = self.add_readings(2, DAY, self.room_m, self.ins)
        self.seal()
        text = self.verify(record_code(records[0])).content.decode()
        self.assertNotIn("MediChill", text)
        self.assertNotIn(record_code(records[1]), text)
        self.assertNotIn(record_code(others[0]), text)
        self.assertEqual(set(self.verify(record_code(records[0])).json()),
                         {"result", "message", "record", "seal", "certificate_available"})

    # TC010.2
    def test_records_changed_after_sealing_are_a_mismatch(self):
        records = self.add_readings(3, DAY)
        self.seal()
        Record.objects.filter(pk=records[0].pk).update(temperature_c=Decimal("5.0"))
        Record.objects.filter(pk=records[1].pk).update(temperature_c=records[1].temperature_c + Decimal("0.1"))
        for record in records[:2]:
            body = self.verify(record_code(record)).json()
            self.assertEqual(body["result"], "MISMATCH")
            self.assertEqual(body["message"], "MISMATCH: This record does not match its blockchain seal. "
                                              "It may have been changed after 01/03/2027.")
            self.assertFalse(body["certificate_available"])
        self.assertEqual(self.verify(record_code(records[2])).json()["result"], "VERIFIED")

    # TC010.3
    def test_unsealed_unknown_and_unreachable(self):
        (pending,) = self.add_readings(1, DAY)
        body = self.verify(record_code(pending)).json()
        self.assertEqual(body["result"], "PENDING")
        self.assertEqual(body["message"], "PENDING: This record will be sealed tonight. Please verify again after 00:05.")
        self.assertIsNone(body["seal"])

        for code in ("REC-2027-999999", "REC-2027-12", "hello", "REC-2027-000001%20OR%201"):
            with self.subTest(code=code):
                response = self.verify(code)
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json(), {"detail": "Record not found. Please check the record ID."})

        # Never VERIFIED without checking the chain (REQ_F402).
        self.seal()
        unavailable = {"detail": "Verification is temporarily unavailable. Please try again later."}
        with mock.patch.object(self.contract, "root_of", side_effect=ChainError("RPC down")):
            response = self.verify(record_code(pending))
        self.assertEqual((response.status_code, response.json()), (503, unavailable))
        with mock.patch("coldchain.verification.SealContract.reader_from_settings",
                        side_effect=ChainNotConfigured("no RPC")):
            response = self.verify(record_code(pending))
        self.assertEqual((response.status_code, response.json()), (503, unavailable))

    def test_a_seal_with_no_contract_is_never_verified(self):
        # seed_demo's stand-in seal names no contract; it must not crash or verify.
        records = self.add_readings(2, DAY)
        seal = self.seal()
        seal.contract_address = ""
        seal.save(update_fields=["contract_address"])
        with mock.patch.object(self.contract, "at", side_effect=ValueError("not an address")):
            response = self.verify(record_code(records[0]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["result"], "MISMATCH")

    # REQ_NF13
    @override_settings(REST_FRAMEWORK={"DEFAULT_THROTTLE_RATES": {"verify": "30/min"}, "NUM_PROXIES": 1})
    def test_thirty_requests_a_minute_per_ip_address(self):
        (record,) = self.add_readings(1, DAY)
        code = record_code(record)
        answers = [self.client.get(f"/api/v1/verify/records/{code}/", HTTP_X_FORWARDED_FOR="203.0.113.7").status_code
                   for _ in range(31)]
        self.assertEqual(answers[:30], [200] * 30)
        self.assertEqual(answers[30], 429)
        other = self.client.get(f"/api/v1/verify/records/{code}/", HTTP_X_FORWARDED_FOR="198.51.100.2")
        self.assertEqual(other.status_code, 200)

    def test_no_login_needed_and_no_cookie_set(self):
        (record,) = self.add_readings(1, DAY)
        response = APIClient().get(f"/api/v1/verify/records/{record_code(record)}/")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("sessionid", response.cookies)

    def test_prototype_verify_route_still_answers(self):
        # CLAUDE.md: /api/v1/verify/<hash>/ must keep working.
        with mock.patch("credential_api.views.get_contract_and_account", side_effect=ValueError("not configured")):
            response = self.client.get("/api/v1/verify/" + "ab" * 32 + "/")
        self.assertEqual(response.status_code, 400)
