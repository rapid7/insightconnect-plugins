import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import Mock, patch

from icon_servicenow.connection.connection import Connection
from icon_servicenow.connection.schema import Input
from insightconnect_plugin_runtime.exceptions import PluginException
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


class TestConnectionResponse(TestCase):
    @parameterized.expand(
        [
            ["domain_and_api_path", "rapid7.service-now.com/api"],
            ["url", "https://rapid7.service-now.com/"],
        ]
    )
    @patch("requests.post", side_effect=Util.mocked_requests)
    def test_instance_with_domain_builds_api_url(self, _name: str, instance: str, mock_post: Mock) -> None:
        connection = Connection()
        connection.logger = Mock()
        connection.connect({**OAUTH_PARAMS, Input.INSTANCE: instance})

        self.assertEqual(connection.base_url, "https://rapid7.service-now.com/")
        self.assertEqual(connection.table_url, "https://rapid7.service-now.com/api/now/table/")

    @patch("requests.get")
    @patch("requests.post", side_effect=Util.mocked_requests)
    def test_html_page_fails_connection_test(self, mock_post: Mock, mock_get: Mock) -> None:
        # ServiceNow serves a web page with a 200 for a URL outside its API
        mock_get.return_value = Mock(
            status_code=200,
            headers={"Content-Type": "text/html;charset=UTF-8"},
            content=b"<html><body>ServiceNow</body></html>",
            text="<html><body>ServiceNow</body></html>",
            url="https://rapid7.service-now.com/api/api/now/table/cmdb_ci?sysparm_limit=1",
        )
        connection = Connection()
        connection.logger = Mock()
        connection.connect(OAUTH_PARAMS)

        with self.assertRaises(PluginException) as error:
            connection.test()

        self.assertEqual(
            error.exception.cause,
            "Received a response in content type 'text/html;charset=UTF-8' rather than JSON "
            "from /api/api/now/table/cmdb_ci.",
        )
        self.assertIn("<html>", error.exception.data)

    @patch("requests.get")
    @patch("requests.post", side_effect=Util.mocked_requests)
    def test_empty_body_is_not_an_error(self, mock_post: Mock, mock_get: Mock) -> None:
        mock_get.return_value = Mock(status_code=200, headers={}, content=b"", text="")
        connection = Connection()
        connection.logger = Mock()
        connection.connect(OAUTH_PARAMS)

        response = connection.request.make_request(f"{connection.table_url}cmdb_ci", "get")

        self.assertIsNone(response.get("resource"))
