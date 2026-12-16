"""The prototype's endpoints must keep working after the FYP changes.

The landing page (immutal.xyz) uses /api/health/, and sync_sheet.py uses /api/v1/issue/.
These tests never call the blockchain.
"""

import os
from unittest import mock

from django.test import TestCase
from django.urls import reverse


class PrototypeEndpointTests(TestCase):
    def test_health_still_answers(self):
        response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(response["Access-Control-Allow-Origin"], "*")

    def test_issue_still_checks_the_api_key(self):
        with mock.patch.dict(os.environ, {"MINT_API_KEY": "test-key"}):
            response = self.client.post(
                "/api/v1/issue/", {}, content_type="application/json", headers={"X-API-KEY": "wrong-key"}
            )
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.json(), {"error": "Unauthorized"})

    def test_verify_url_is_unchanged(self):
        self.assertEqual(reverse("verify_credential", args=["abc123"]), "/api/v1/verify/abc123/")
