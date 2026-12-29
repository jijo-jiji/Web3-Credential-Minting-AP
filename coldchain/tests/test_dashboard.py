"""The operator dashboard endpoint (UC022, REQ_F702).

Covers the STP test cases TC022.1 and TC022.2, the access rules (REQ_NF04) and Malaysia dates.
"""

from datetime import date, datetime, timedelta
from datetime import timezone as dt_timezone
from decimal import Decimal
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase

from coldchain.dates import malaysia_time, malaysia_today
from coldchain.demo import FAKE_TX_HASH, MEDICHILL, create_demo_data
from coldchain.models import Company, DataLogger, Product, Record, Seal

URL = "/api/v1/dashboard/summary/"

# TC022.1 expects 2 open excursion cases and 3 active shipments. Cases, shipments and alerts
# come in FYP2 (UC015, UC017, UC021), so until then these are always 0 and empty.
NOT_BUILT_YET = {
    "open_excursion_cases": 0,
    "active_shipments": 0,
    "recent_alerts": [],
    "warnings": {"alert_not_delivered": False, "readings_without_rule": 0},
}


class DashboardSummaryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_demo_data(password="test-password")
        users = get_user_model().objects
        cls.coldlink_operator = users.get(username="coldlink.operator")
        cls.coldlink_qa = users.get(username="coldlink.qa")
        cls.medichill_operator = users.get(username="medichill.operator")

    def get_summary(self, user, **params):
        self.client.force_login(user)
        return self.client.get(URL, params)

    def give_medichill_a_product_and_logger(self):
        medichill = Company.objects.get(name=MEDICHILL)
        product = Product.objects.create(company=medichill, code="BCG-01", name="BCG vaccine")
        logger = DataLogger.objects.create(company=medichill, code="MC-0001")
        return medichill, product, logger

    # TC022.1 step 1
    def test_normal_day(self):
        response = self.get_summary(self.coldlink_operator, date="2027-03-02")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "date": "2027-03-02",
                "product": None,
                "records_imported_today": 216,
                "records_pending_seal": 216,
                "last_seal": {
                    "date": "2027-03-01",
                    "status": "Confirmed",
                    "record_count": 228,
                    "tx_url": settings.EXPLORER_TX_URL + FAKE_TX_HASH,
                },
                **NOT_BUILT_YET,
            },
        )

    # TC022.1 step 3
    def test_product_filter(self):
        data = self.get_summary(self.coldlink_operator, date="2027-03-02", product="HBV-01").json()
        self.assertEqual(data["product"], "HBV-01")
        self.assertEqual(data["records_imported_today"], 144)
        self.assertEqual(data["records_pending_seal"], 144)
        # Only HBV-01 records count in the last seal: 144 from Cold Room A and 12 from the truck.
        self.assertEqual(data["last_seal"]["record_count"], 156)

        data = self.get_summary(self.coldlink_operator, date="2027-03-02", product="INS-01").json()
        self.assertEqual(data["records_imported_today"], 72)
        self.assertEqual(data["records_pending_seal"], 72)
        self.assertEqual(data["last_seal"]["record_count"], 72)

    # TC022.2 step 1
    def test_new_company_sees_zeros_and_no_seal(self):
        response = self.get_summary(self.medichill_operator, date="2027-03-02")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "date": "2027-03-02",
                "product": None,
                "records_imported_today": 0,
                "records_pending_seal": 0,
                "last_seal": None,
                **NOT_BUILT_YET,
            },
        )

    def test_operator_never_sees_another_companys_figures(self):
        for day in ["2027-03-01", "2027-03-02", "2027-03-03"]:
            data = self.get_summary(self.medichill_operator, date=day).json()
            self.assertEqual(data["records_imported_today"], 0, day)
            self.assertEqual(data["records_pending_seal"], 0, day)
            self.assertIsNone(data["last_seal"], day)
        # ColdLink's product codes are unknown to a MediChill user.
        response = self.get_summary(self.medichill_operator, date="2027-03-02", product="HBV-01")
        self.assertEqual(response.status_code, 400)

    def test_shared_seal_shows_only_own_record_count(self):
        # One seal holds every company's records. Here MediChill has 5 records in ColdLink's seal.
        medichill, product, logger = self.give_medichill_a_product_and_logger()
        seal = Seal.objects.get(seal_date=date(2027, 3, 1))
        for minute in range(5):
            Record.objects.create(
                company=medichill,
                product=product,
                logger=logger,
                recorded_at=malaysia_time(date(2027, 3, 1), 8, minute),
                temperature_c=Decimal("5.0"),
                created_at=malaysia_time(date(2027, 3, 1), 9),
                seal=seal,
                status=Record.Status.SEALED,
            )
        medichill_seal = self.get_summary(self.medichill_operator, date="2027-03-02").json()["last_seal"]
        coldlink_seal = self.get_summary(self.coldlink_operator, date="2027-03-02").json()["last_seal"]
        self.assertEqual(medichill_seal["record_count"], 5)
        self.assertEqual(coldlink_seal["record_count"], 228)

    def test_qa_officer_is_refused(self):
        response = self.get_summary(self.coldlink_qa, date="2027-03-02")
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("records_imported_today", response.json())

    def test_user_without_a_company_is_refused(self):
        admin = get_user_model().objects.create_superuser("admin", password="test-password")
        response = self.get_summary(admin, date="2027-03-02")
        self.assertEqual(response.status_code, 403)

    def test_not_logged_in_is_refused(self):
        response = self.client.get(URL, {"date": "2027-03-02"})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("records_imported_today", response.json())

    def test_invalid_date_is_rejected(self):
        for bad_date in ["02/03/2027", "2027-3-2", "2027-02-30", "today"]:
            response = self.get_summary(self.coldlink_operator, date=bad_date)
            self.assertEqual(response.status_code, 400, bad_date)
            self.assertEqual(
                response.json(), {"date": ["Enter the date as YYYY-MM-DD, for example 2027-03-02."]}
            )

    def test_unknown_product_is_rejected(self):
        response = self.get_summary(self.coldlink_operator, date="2027-03-02", product="XYZ-99")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.json(), {"product": ['Your company has no product with the code "XYZ-99".']}
        )

    def test_date_defaults_to_today_in_malaysia(self):
        data = self.get_summary(self.coldlink_operator).json()
        self.assertEqual(data["date"], malaysia_today().isoformat())

    def test_days_follow_malaysia_time_not_utc(self):
        # 23:59 on 2 March in Malaysia is 15:59 UTC. 00:01 on 3 March in Malaysia is still
        # 2 March in UTC (16:01), but it belongs to 3 March here.
        medichill, product, logger = self.give_medichill_a_product_and_logger()
        for saved_at in [malaysia_time(date(2027, 3, 2), 23, 59), malaysia_time(date(2027, 3, 3), 0, 1)]:
            Record.objects.create(
                company=medichill,
                product=product,
                logger=logger,
                recorded_at=saved_at - timedelta(minutes=5),
                temperature_c=Decimal("5.0"),
                created_at=saved_at,
            )
        march_2 = self.get_summary(self.medichill_operator, date="2027-03-02").json()
        march_3 = self.get_summary(self.medichill_operator, date="2027-03-03").json()
        self.assertEqual(march_2["records_imported_today"], 1)
        self.assertEqual(march_3["records_imported_today"], 1)
        # Pending seal counts the records saved on or before the date.
        self.assertEqual(march_2["records_pending_seal"], 1)
        self.assertEqual(march_3["records_pending_seal"], 2)

    def test_last_seal_is_from_before_the_date(self):
        data = self.get_summary(self.coldlink_operator, date="2027-03-01").json()
        self.assertEqual(data["records_imported_today"], 228)
        self.assertIsNone(data["last_seal"])
        # Those 228 records are sealed by now, so none is pending.
        self.assertEqual(data["records_pending_seal"], 0)

    def test_records_in_an_unconfirmed_seal_still_count_as_pending(self):
        # The seal for 02/03/2027 is sent but not confirmed yet, so it has no transaction link.
        seal = Seal.objects.create(seal_date=date(2027, 3, 2), status=Seal.Status.PENDING, record_count=216)
        Record.objects.filter(seal__isnull=True).update(seal=seal)

        data = self.get_summary(self.coldlink_operator, date="2027-03-03").json()
        self.assertEqual(
            data["last_seal"],
            {"date": "2027-03-02", "status": "Pending", "record_count": 216, "tx_url": None},
        )
        self.assertEqual(data["records_pending_seal"], 216)

    # REQ_F303. A failed seal holds no records: they stay Pending Seal for the next seal.
    def fail_seal(self, day):
        return Seal.objects.create(seal_date=day, status=Seal.Status.FAILED, record_count=216)

    def test_failed_seal_shows_instead_of_the_older_confirmed_one(self):
        self.fail_seal(date(2027, 3, 2))
        data = self.get_summary(self.coldlink_operator, date="2027-03-03").json()
        self.assertEqual(
            data["last_seal"],
            {"date": "2027-03-02", "status": "Failed", "record_count": 216, "tx_url": None},
        )
        self.assertEqual(data["records_pending_seal"], 216)

        data = self.get_summary(self.coldlink_operator, date="2027-03-03", product="HBV-01").json()
        self.assertEqual(data["last_seal"]["status"], "Failed")
        self.assertEqual(data["last_seal"]["record_count"], 144)

        # The seal for 02/03/2027 runs after that day ends, so that day still shows the one before.
        data = self.get_summary(self.coldlink_operator, date="2027-03-02").json()
        self.assertEqual(data["last_seal"]["date"], "2027-03-01")

    def test_failed_seal_shows_only_to_companies_with_records_waiting_for_it(self):
        self.fail_seal(date(2027, 3, 2))
        data = self.get_summary(self.medichill_operator, date="2027-03-03").json()
        self.assertIsNone(data["last_seal"])

        # On 03/03/2027 only MediChill has a new record, and it's their first seal. ColdLink's
        # records were sealed before that, so MediChill's failure says nothing about them.
        Record.objects.filter(seal__isnull=True).update(
            seal=Seal.objects.get(seal_date=date(2027, 3, 1)), status=Record.Status.SEALED
        )
        medichill, product, logger = self.give_medichill_a_product_and_logger()
        Record.objects.create(
            company=medichill,
            product=product,
            logger=logger,
            recorded_at=malaysia_time(date(2027, 3, 3), 8),
            temperature_c=Decimal("5.0"),
            created_at=malaysia_time(date(2027, 3, 3), 9),
        )
        self.fail_seal(date(2027, 3, 3))
        medichill_seal = self.get_summary(self.medichill_operator, date="2027-03-04").json()["last_seal"]
        coldlink_seal = self.get_summary(self.coldlink_operator, date="2027-03-04").json()["last_seal"]
        self.assertEqual((medichill_seal["status"], medichill_seal["record_count"]), ("Failed", 1))
        self.assertEqual((coldlink_seal["date"], coldlink_seal["status"]), ("2027-03-01", "Confirmed"))

    def test_next_confirmed_seal_replaces_the_failed_one(self):
        self.fail_seal(date(2027, 3, 2))
        next_seal = Seal.objects.create(
            seal_date=date(2027, 3, 3), status=Seal.Status.CONFIRMED, record_count=216
        )
        Record.objects.filter(seal__isnull=True).update(seal=next_seal, status=Record.Status.SEALED)

        data = self.get_summary(self.coldlink_operator, date="2027-03-04").json()
        self.assertEqual((data["last_seal"]["date"], data["last_seal"]["status"]), ("2027-03-03", "Confirmed"))
        self.assertEqual(data["last_seal"]["record_count"], 216)
        # Looking back at the day in between still shows what happened.
        data = self.get_summary(self.coldlink_operator, date="2027-03-03").json()
        self.assertEqual((data["last_seal"]["date"], data["last_seal"]["status"]), ("2027-03-02", "Failed"))


class MalaysiaDateTests(SimpleTestCase):
    def test_today_in_malaysia_is_ahead_of_utc(self):
        # 16:30 UTC on 1 March is already 00:30 on 2 March in Malaysia.
        utc_moment = datetime(2027, 3, 1, 16, 30, tzinfo=dt_timezone.utc)
        with mock.patch("django.utils.timezone.now", return_value=utc_moment):
            self.assertEqual(malaysia_today(), date(2027, 3, 2))
