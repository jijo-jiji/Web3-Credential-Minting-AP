"""The me/ and products/ endpoints, and the seed_demo command."""

from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase

from coldchain.demo import create_demo_data
from coldchain.models import Company, DataLogger, Product, Record, Seal


class MeAndProductsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_demo_data(password="test-password")

    def log_in(self, username):
        self.client.force_login(get_user_model().objects.get(username=username))

    def test_me_shows_name_role_and_company(self):
        self.log_in("coldlink.operator")
        response = self.client.get("/api/v1/me/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"name": "Aiman", "role": "operator", "company": "ColdLink Logistics Sdn Bhd"},
        )

    def test_me_refuses_anyone_not_logged_in(self):
        self.assertEqual(self.client.get("/api/v1/me/").status_code, 403)

    def test_products_of_own_company_for_any_role(self):
        self.log_in("coldlink.qa")
        response = self.client.get("/api/v1/products/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            [{"code": "HBV-01", "name": "Hepatitis B vaccine"}, {"code": "INS-01", "name": "Insulin"}],
        )

    def test_products_never_show_another_companys(self):
        self.log_in("medichill.operator")
        self.assertEqual(self.client.get("/api/v1/products/").json(), [])

    def test_products_refuse_anyone_not_logged_in(self):
        self.assertEqual(self.client.get("/api/v1/products/").status_code, 403)


class SeedDemoTests(TestCase):
    def test_refuses_when_debug_is_off(self):
        with self.settings(DEBUG=False), self.assertRaises(CommandError):
            call_command("seed_demo", stdout=StringIO())
        self.assertFalse(Company.objects.exists())

    def test_creates_the_stp_data_once_even_if_run_twice(self):
        output = StringIO()
        with self.settings(DEBUG=True):
            call_command("seed_demo", stdout=output)
            call_command("seed_demo", stdout=output)
        self.assertEqual(Record.objects.count(), 228 + 216)
        self.assertEqual(Record.objects.filter(status=Record.Status.SEALED).count(), 228)
        self.assertIn("coldlink.operator", output.getvalue())
        self.assertIn("ColdLink already had records, so none were added.", output.getvalue())

    def test_no_readings_creates_only_the_companies_logins_and_products(self):
        # For a demo database that holds only real data: imported files and real seals.
        output = StringIO()
        with self.settings(DEBUG=True):
            call_command("seed_demo", "--no-readings", stdout=output)
        self.assertEqual(Company.objects.count(), 2)
        self.assertEqual(get_user_model().objects.count(), 3)
        self.assertEqual(sorted(Product.objects.values_list("code", flat=True)), ["HBV-01", "INS-01"])
        self.assertFalse(DataLogger.objects.exists())
        self.assertFalse(Record.objects.exists())
        self.assertFalse(Seal.objects.exists())
        self.assertIn("with no readings", output.getvalue())
