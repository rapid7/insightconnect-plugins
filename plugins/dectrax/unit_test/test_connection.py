import os
import sys
from unittest import TestCase
from unittest.mock import MagicMock, patch

import requests
from insightconnect_plugin_runtime.exceptions import ConnectionTestException

sys.path.append(os.path.abspath("../"))
sys.path.append(os.path.abspath("./"))

from icon_dectrax.connection.connection import Connection


class TestConnection(TestCase):
    def setUp(self):
        self.connection = Connection()
        self.connection.logger = MagicMock()
        self.connection.connect(
            {
                "url": "https://api.grid.dectrax.com/",
                "api_key": {"secretKey": "test-key"},
                "ssl_verify": True,
            }
        )

    @patch("requests.get")
    def test_connection_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_get.return_value = mock_response

        result = self.connection.test()
        self.assertEqual(result, {"success": True})
        mock_get.assert_called_once_with(
            "https://api.grid.dectrax.com/api/nodes",
            headers=self.connection.headers,
            verify=True,
            timeout=10,
        )
        self.assertEqual(self.connection.headers.get("Authorization"), "Bearer test-key")

    @patch("requests.get")
    def test_connection_invalid_api_key(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = '{"error":"Unauthorized"}'
        mock_get.return_value = mock_response

        with self.assertRaises(ConnectionTestException) as ctx:
            self.connection.test()
        self.assertEqual(ctx.exception.data, '{"error":"Unauthorized"}')

    @patch("requests.get")
    def test_connection_server_error(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"
        mock_get.return_value = mock_response

        with self.assertRaises(ConnectionTestException) as ctx:
            self.connection.test()
        self.assertEqual(ctx.exception.data, "Internal Server Error")

    @patch("requests.get")
    def test_connection_request_exception(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout("timed out")

        with self.assertRaises(ConnectionTestException) as ctx:
            self.connection.test()
        self.assertIn("timed out", ctx.exception.data)

    def test_connection_missing_api_key(self):
        conn = Connection()
        conn.logger = MagicMock()
        conn.connect({"url": "https://api.grid.dectrax.com", "api_key": {"secretKey": ""}, "ssl_verify": True})

        with self.assertRaises(ConnectionTestException):
            conn.test()
