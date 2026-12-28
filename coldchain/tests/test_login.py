"""What the login screen (UC002) counts on from Django's own session login, /api-auth/login/.

frontend/lib/api.ts tells a good login from a bad one by how Django answers. If that answer ever
changed, the login screen would stop working with nothing else failing, so it's checked here.
"""

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from coldchain.demo import create_demo_data

LOGIN = "/api-auth/login/"
ME = "/api/v1/me/"
PASSWORD = "test-password"


class LoginTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_demo_data(password=PASSWORD, with_readings=False)

    def setUp(self):
        # Like a real browser: the test client leaves out Django's CSRF check unless asked.
        self.client = Client(enforce_csrf_checks=True)

    def log_in(self, username, password):
        # The app opens the login page first, because that sets the csrftoken cookie.
        self.client.get(LOGIN)
        return self.client.post(
            LOGIN,
            {"username": username, "password": password},
            headers={"X-CSRFToken": self.client.cookies["csrftoken"].value},
        )

    def test_right_password_answers_with_a_redirect_and_logs_in(self):
        self.assertEqual(self.log_in("coldlink.operator", PASSWORD).status_code, 302)
        self.assertEqual(self.client.get(ME).json()["name"], "Aiman")

    def test_wrong_password_and_unknown_username_get_the_same_plain_200(self):
        for username in ("coldlink.operator", "nobody"):
            with self.subTest(username=username):
                self.assertEqual(self.log_in(username, "wrong").status_code, 200)
                self.assertEqual(self.client.get(ME).status_code, 403)

    def test_deactivated_account_cannot_log_in(self):
        # REQ_F105
        get_user_model().objects.filter(username="coldlink.operator").update(is_active=False)
        self.assertEqual(self.log_in("coldlink.operator", PASSWORD).status_code, 200)
        self.assertEqual(self.client.get(ME).status_code, 403)

    def test_login_without_the_csrf_token_is_refused(self):
        response = self.client.post(LOGIN, {"username": "coldlink.operator", "password": PASSWORD})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.get(ME).status_code, 403)

    def test_account_without_a_company_is_told_so(self):
        get_user_model().objects.create_user("no.company", password=PASSWORD)
        self.assertEqual(self.log_in("no.company", PASSWORD).status_code, 302)
        response = self.client.get(ME)
        self.assertEqual(response.status_code, 403)
        self.assertIn("not linked to a company", response.json()["detail"])
