import os
import sys
from unittest import TestCase
from unittest.mock import MagicMock, patch

import requests
from insightconnect_plugin_runtime.exceptions import PluginException

sys.path.append(os.path.abspath("../"))
sys.path.append(os.path.abspath("./"))

from icon_dectrax.actions.get_attacker_ips import GetAttackerIps
from icon_dectrax.actions.get_attacker_ips.schema import Input, Output
from icon_dectrax.connection.connection import Connection


class TestGetAttackerIps(TestCase):
    def setUp(self):
        self.connection = Connection()
        self.connection.logger = MagicMock()
        self.connection.connect(
            {
                "url": "https://api.grid.dectrax.com",
                "api_key": {"secretKey": "test-key"},
                "ssl_verify": True,
            }
        )
        self.action = GetAttackerIps()
        self.action.connection = self.connection
        self.action.logger = MagicMock()

    @patch("requests.get")
    def test_get_attacker_ips_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "attacks": [
                {"ip": "198.51.100.24", "protocol": "ssh"},
                {"ip": "203.0.113.88", "protocol": "http"},
                {"ip": "198.51.100.24", "protocol": "redis"},
            ]
        }
        mock_get.return_value = mock_response

        response = self.action.run({Input.LIMIT: 100})
        self.assertEqual(
            response,
            {
                Output.ATTACKERS: ["198.51.100.24", "203.0.113.88"],
                Output.COUNT: 2,
            },
        )
        mock_get.assert_called_once_with(
            "https://api.grid.dectrax.com/api/attacks/recent",
            params={"limit": 500},
            headers=self.connection.headers,
            verify=True,
            timeout=15,
        )
        self.assertEqual(mock_get.call_args.kwargs["headers"].get("Authorization"), "Bearer test-key")

    @patch("requests.get")
    def test_get_attacker_ips_limit_truncates_unique(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "attacks": [
                {"ip": "198.51.100.1", "protocol": "ssh"},
                {"ip": "198.51.100.1", "protocol": "ssh"},
                {"ip": "203.0.113.2", "protocol": "http"},
                {"ip": "192.0.2.3", "protocol": "redis"},
            ]
        }
        mock_get.return_value = mock_response

        response = self.action.run({Input.LIMIT: 2})
        self.assertEqual(
            response,
            {
                Output.ATTACKERS: ["198.51.100.1", "203.0.113.2"],
                Output.COUNT: 2,
            },
        )
        mock_get.assert_called_once_with(
            "https://api.grid.dectrax.com/api/attacks/recent",
            params={"limit": 100},
            headers=self.connection.headers,
            verify=True,
            timeout=15,
        )

    @patch("requests.get")
    def test_get_attacker_ips_missing_attacks_key_raises(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = '{"unexpected": []}'
        mock_response.json.return_value = {"unexpected": []}
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.LIMIT: 10})
        self.assertEqual(ctx.exception.data, '{"unexpected": []}')

    @patch("requests.get")
    def test_get_attacker_ips_list_body_raises(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "[]"
        mock_response.json.return_value = []
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.LIMIT: 10})
        self.assertEqual(ctx.exception.data, "[]")

    @patch("requests.get")
    def test_get_attacker_ips_non_200(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 502
        mock_response.text = "Bad Gateway"
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.LIMIT: 10})
        self.assertEqual(ctx.exception.data, "Bad Gateway")

    @patch("requests.get")
    def test_get_attacker_ips_invalid_json(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "<html>proxy error</html>"
        mock_response.json.side_effect = ValueError("No JSON object could be decoded")
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.LIMIT: 10})
        self.assertEqual(ctx.exception.data, "<html>proxy error</html>")

    @patch("requests.get")
    def test_get_attacker_ips_request_exception(self, mock_get):
        mock_get.side_effect = requests.exceptions.ConnectionError("connection refused")

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.LIMIT: 10})
        self.assertIn("connection refused", ctx.exception.data)
