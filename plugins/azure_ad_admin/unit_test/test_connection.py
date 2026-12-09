import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import MagicMock, patch

import requests
from insightconnect_plugin_runtime.exceptions import ConnectionTestException, PluginException
from parameterized import parameterized

from util import Util


def token_response(status_code: int, text: str, content_type: str, json_error: bool = False) -> MagicMock:
    mocked = MagicMock(status_code=status_code, text=text, headers={"Content-Type": content_type})
    if json_error:
        mocked.json.side_effect = ValueError("not json")
    else:
        mocked.json.return_value = {}
    return mocked


class TestConnection(TestCase):
    def setUp(self) -> None:
        self.connection = Util.build_connection()

    @patch("requests.post", return_value=token_response(401, "invalid_client reply", "application/json"))
    def test_failure(self, _mock_post: MagicMock) -> None:
        # This should fail with a ConnectionTestException
        with self.assertRaises(ConnectionTestException) as context:
            self.connection.test()

        # The token endpoint reply must reach the connection test result
        self.assertIn("invalid_client reply", str(context.exception.data))

    @patch("requests.post", side_effect=requests.exceptions.ConnectionError("name resolution failed"))
    def test_request_exception(self, _mock_post: MagicMock) -> None:
        # This should fail with a PluginException
        with self.assertRaises(PluginException) as context:
            self.connection.get_auth_token()

        # Keep the original error text, so DNS failure and refused connection can be told apart
        self.assertIn("name resolution failed", str(context.exception.data))

    @parameterized.expand(
        [
            # 200 reply that is not JSON
            ("not_json", "<html>secret body</html>", "text/html", True),
            # 200 reply that is JSON without an access token
            ("no_token", "secret body", "application/json", False),
        ]
    )
    def test_unexpected_response(self, _name: str, text: str, content_type: str, json_error: bool) -> None:
        reply = token_response(200, text, content_type, json_error)
        with patch("requests.post", return_value=reply):
            # This should fail with a PluginException
            with self.assertRaises(PluginException) as context:
                self.connection.get_auth_token()

        # Status and content type help diagnose it, the body of a token endpoint is not exposed
        self.assertIn("200", str(context.exception.data))
        self.assertIn(content_type, str(context.exception.data))
        self.assertNotIn("secret body", str(context.exception.data))
