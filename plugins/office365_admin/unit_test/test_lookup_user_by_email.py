import sys
import os

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import MagicMock, patch

import requests
from insightconnect_plugin_runtime.exceptions import PluginException

from komand_office365_admin.actions.lookup_user_by_email import LookupUserByEmail

USERS_URL = "https://graph.microsoft.com/v1.0/tenant-id/users"
HEADERS = {"Authorization": "Bearer token", "Content-Type": "application/json"}


@patch("komand_office365_admin.actions.lookup_user_by_email.action.requests.get")
class TestLookupUserByEmail(TestCase):
    def setUp(self) -> None:
        self.action = LookupUserByEmail()
        self.action.connection = MagicMock(access_token="token", tenant_id="tenant-id")

    def test_filter(self, mock_get: MagicMock) -> None:
        tests = [
            ("plain address", "user@example.com", "userPrincipalName eq 'user@example.com'"),
            ("single quote", "o'brien@example.com", "userPrincipalName eq 'o''brien@example.com'"),
            ("two single quotes", "d'arcy.o'neil@example.com", "userPrincipalName eq 'd''arcy.o''neil@example.com'"),
        ]
        for name, email_address, expected_filter in tests:
            with self.subTest(name):
                mock_get.reset_mock()
                mock_get.return_value.json.return_value = {"value": []}

                result = self.action.run({"email_address": email_address})

                self.assertEqual({"user": {"value": []}}, result)
                mock_get.assert_called_once_with(
                    USERS_URL, headers=HEADERS, params={"$filter": expected_filter}, timeout=60
                )

    def test_error_response_raises_plugin_exception(self, mock_get: MagicMock) -> None:
        mock_get.return_value.raise_for_status.side_effect = requests.HTTPError("400 Client Error")
        mock_get.return_value.status_code = 400
        mock_get.return_value.text = "Bad Request"

        with self.assertRaises(PluginException) as context:
            self.action.run({"email_address": "user@example.com"})

        self.assertEqual("The response from Office365 indicated something went wrong: 400", context.exception.cause)
        self.assertEqual("Bad Request", context.exception.data)

    def test_request_failure_raises_plugin_exception(self, mock_get: MagicMock) -> None:
        mock_get.side_effect = requests.ConnectionError("connection refused")

        with self.assertRaises(PluginException) as context:
            self.action.run({"email_address": "user@example.com"})

        self.assertEqual("Error with the Lookup User by Email request.", context.exception.cause)
        self.assertEqual("connection refused", context.exception.data)
