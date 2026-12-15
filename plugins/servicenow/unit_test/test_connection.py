import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import Mock, patch

from icon_servicenow.connection.connection import Connection
from icon_servicenow.connection.schema import Input
from parameterized import parameterized

from util import Util

OAUTH_PARAMS = {
    Input.INSTANCE: "rapid7",
    Input.CLIENT_ID: "blah",
    Input.CLIENT_SECRET: {"secretKey": "blah"},
}


class TestConnectionSslVerify(TestCase):
    @parameterized.expand(
        [
            # Verification turned on in the connection
            ("enabled", {Input.SSL_VERIFY: True}, True),
            # Verification turned off in the connection
            ("disabled", {Input.SSL_VERIFY: False}, False),
            # Connection saved before the input existed
            ("missing", {}, False),
        ]
    )
    @patch("requests.get")
    @patch("requests.post", side_effect=Util.mocked_requests)
    def test_ssl_verify(
        self, _name: str, ssl_params: dict[str, bool], expected_verify: bool, mock_post: Mock, mock_get: Mock
    ) -> None:
        # Return the same response for each call
        mock_get.return_value = Mock(
            status_code=200,
            headers={"Content-Type": "application/json"},
            json=Mock(return_value={"result": []}),
        )
        connection = Connection()
        connection.logger = Mock()
        connection.connect({**OAUTH_PARAMS, **ssl_params})

        connection.request.make_request(f"{connection.table_url}cmdb_ci", "get")

        # The OAuth token request always verifies, as before the input existed
        mock_post.assert_called_once()
        self.assertNotIn("verify", mock_post.call_args.kwargs)

        # The setting is used for the API request
        mock_get.assert_called_once()
        self.assertEqual(mock_get.call_args.kwargs.get("verify"), expected_verify)
