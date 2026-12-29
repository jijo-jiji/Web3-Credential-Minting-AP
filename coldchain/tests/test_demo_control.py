"""The demo control page (/demo/): who can open it, and that its buttons do the runbook's steps."""

from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.test import override_settings

from coldchain import demo_control
from coldchain.fingerprints import give_fingerprints
from coldchain.models import Record, Seal
from coldchain.sealing import Verdict, check_record
from coldchain.tests.test_sealing import DAY, SealTestCase

TODAY = DAY + timedelta(days=1)


@override_settings(DEBUG=True, CSRF_TRUSTED_ORIGINS=["http://localhost:3001"])
class DemoControlTests(SealTestCase):
    def setUp(self):
        super().setUp()
        for target in ("coldchain.demo_control.SealContract.reader_from_settings",
                       "coldchain.sealing.SealContract.from_settings"):
            patcher = mock.patch(target, return_value=self.contract)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch("coldchain.demo_control.malaysia_today", return_value=TODAY)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client.force_login(get_user_model().objects.create_superuser("presenter"))

    def press(self, path, **data):
        response = self.client.post(f"/demo/{path}", data, follow=True)
        return [str(message) for message in response.context["messages"]], response.content.decode()

    def press_seal(self):
        return self.press("seal/", day=DAY.isoformat())

    def test_only_a_superuser_with_debug_on(self):
        paths = ["", "connection/", "seal/", "check/", "tamper/1/", "restore/1/"]
        send = lambda path: self.client.get("/demo/") if not path else self.client.post(f"/demo/{path}")  # noqa: E731
        with override_settings(DEBUG=False):
            self.assertEqual([send(path).status_code for path in paths], [404] * 6)
        self.client.force_login(get_user_model().objects.create_user("staff", is_staff=True))
        self.assertEqual([send(path).status_code for path in paths], [404] * 6)
        self.client.logout()
        for path in paths:
            self.assertRegex(send(path)["Location"], r"^/admin/login/")
        self.assertEqual(self.contract.sent, [])

    def test_the_buttons_need_a_post_and_a_csrf_token(self):
        self.add_readings(2, DAY)
        self.assertEqual(self.client.get("/demo/seal/").status_code, 405)
        strict = self.client_class(enforce_csrf_checks=True)
        strict.force_login(get_user_model().objects.get(username="presenter"))
        self.assertEqual(strict.post("/demo/seal/", {"day": DAY.isoformat()}).status_code, 403)
        self.assertEqual(self.contract.sent, [])

    def test_the_whole_demo(self):
        records = self.add_readings(6, DAY)
        Record.objects.filter(pk=records[2].pk).delete()
        cold = self.add_readings(1, DAY, start=50)[0]
        cold.temperature_c = Decimal("-1.3")
        give_fingerprints([cold])
        cold.save()

        page = self.client.get("/demo/").content.decode()
        self.assertIn("Seal 1 March 2027?", page)
        self.assertNotIn("4. Tamper", page)

        said, page = self.press_seal()
        self.assertIn("Sealed. 6 readings of 01/03/2027", said[0])
        self.assertEqual(len(self.contract.sent), 1)
        self.assertIn("http://localhost:3001/verify?id=REC-2027-", page)
        self.assertNotIn("Yes, seal it", page)

        said, _ = self.press("check/", day=DAY.isoformat())
        self.assertIn("Complete. All 6 records", said[0])

        said, page = self.press(f"tamper/{cold.pk}/")
        self.assertIn("was changed to 4.0 °C", said[0])
        self.assertIn("Put original back", page)
        cold.refresh_from_db()
        self.assertEqual(check_record(cold, self.contract), Verdict.MISMATCH)
        said, _ = self.press("check/", day=DAY.isoformat())
        self.assertIn("Missing: 0. Changed: 1.", said[0])

        said, page = self.press(f"restore/{cold.pk}/")
        self.assertIn("is back to -1.3 °C", said[0])
        self.assertNotIn("Put original back", page)
        cold.refresh_from_db()
        self.assertEqual(cold.temperature_c, Decimal("-1.3"))
        self.assertEqual(check_record(cold, self.contract), Verdict.VERIFIED)

    def test_seal_refuses_another_date_and_an_empty_day(self):
        said, _ = self.press_seal()
        self.assertIn("no readings to seal", said[0])
        self.add_readings(2, TODAY)  # saved today: not yet
        said, page = self.press_seal()
        self.assertIn("no readings to seal", said[0])
        self.assertIn("2 saved today can be sealed tomorrow", page)
        self.add_readings(2, DAY, start=20)
        said, _ = self.press("seal/", day=TODAY.isoformat())
        self.assertIn("The date has changed", said[0])
        self.assertEqual((self.contract.sent, Seal.objects.count()), ([], 0))

    def test_a_second_press_sends_nothing_more(self):
        self.add_readings(2, DAY)
        with demo_control._sealing:
            said, _ = self.press_seal()
            self.assertIn("already running", said[0])
        self.press_seal()
        self.press_seal()
        self.assertEqual(len(self.contract.sent), 1)

    def test_a_failed_seal_can_be_pressed_again(self):
        self.add_readings(2, DAY)
        self.contract.fail_sends = 1
        said, page = self.press_seal()
        self.assertIn("Not confirmed", said[0])
        self.assertIn("Yes, seal it", page)
        self.assertIn("Sealed. 2 readings", self.press_seal()[0][0])

    def test_only_sealed_readings_can_be_tampered_with(self):
        (record,) = self.add_readings(1, DAY)
        self.assertIn("Nothing was changed", self.press(f"tamper/{record.pk}/")[0][0])
        record.refresh_from_db()
        self.assertEqual(record.temperature_c, Decimal("4.5"))

    def test_restore_changes_nothing_when_more_than_the_temperature_changed(self):
        (record,) = self.add_readings(1, DAY)
        self.press_seal()
        Record.objects.filter(pk=record.pk).update(location="Elsewhere", temperature_c=Decimal("4.0"))
        self.assertIn("nothing was changed", self.press(f"restore/{record.pk}/")[0][0])
        self.assertIn("nothing was changed", self.press("restore/999999/")[0][0])

    def test_a_change_made_elsewhere_is_listed_after_checking_the_day(self):
        records = self.add_readings(9, DAY)
        self.press_seal()
        Record.objects.filter(pk=records[8].pk).update(temperature_c=Decimal("4.0"))
        _, page = self.press("check/", day=DAY.isoformat())
        self.assertIn(f"/demo/restore/{records[8].pk}/", page)

    def test_connection_problems_never_show_the_key_or_the_rpc_address(self):
        with mock.patch("coldchain.demo_control.SealContract.reader_from_settings",
                        side_effect=RuntimeError("https://rpc.example/secret-key")):
            said, page = self.press("connection/")
        self.assertIn("can't be reached", said[0])
        self.assertNotIn("secret-key", page)
