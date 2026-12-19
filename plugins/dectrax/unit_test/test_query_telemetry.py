import os
import sys
from unittest import TestCase
from unittest.mock import MagicMock, patch

import requests
from insightconnect_plugin_runtime.exceptions import PluginException

sys.path.append(os.path.abspath("../"))
sys.path.append(os.path.abspath("./"))

from icon_dectrax.actions.query_telemetry import QueryTelemetry
from icon_dectrax.actions.query_telemetry.schema import Input, Output
from icon_dectrax.connection.connection import Connection


class TestQueryTelemetry(TestCase):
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
        self.action = QueryTelemetry()
        self.action.connection = self.connection
        self.action.logger = MagicMock()

    @patch("requests.get")
    def test_query_telemetry_found(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "success": True,
            "recent_events": [
                {"timestamp": 1796209815893, "protocol": "ssh", "port": 2222},
                {"timestamp": 1796209814663, "protocol": "HTTP", "port": 8080},
            ],
        }
        mock_get.return_value = mock_response

        response = self.action.run({Input.IP: "198.51.100.24"})
        self.assertEqual(
            response,
            {
                Output.FOUND: True,
                Output.EVENTS_COUNT: 2,
                Output.PROTOCOLS: ["http", "ssh"],
            },
        )
        mock_get.assert_called_once_with(
            "https://api.grid.dectrax.com/api/intel/ip/198.51.100.24",
            params=None,
            headers=self.connection.headers,
            verify=True,
            timeout=15,
        )
        self.assertEqual(mock_get.call_args.kwargs["headers"].get("Authorization"), "Bearer test-key")

    @patch("requests.get")
    def test_query_telemetry_empty_events_200(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"success": True, "recent_events": []}
        mock_get.return_value = mock_response

        response = self.action.run({Input.IP: "192.0.2.1"})
        self.assertEqual(
            response,
            {
                Output.FOUND: False,
                Output.EVENTS_COUNT: 0,
                Output.PROTOCOLS: [],
            },
        )

    @patch("requests.get")
    def test_query_telemetry_missing_recent_events_raises(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = '{"success": true, "threat_score": 85}'
        mock_response.json.return_value = {"success": True, "threat_score": 85}
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.IP: "198.51.100.24"})
        self.assertEqual(ctx.exception.data, '{"success": true, "threat_score": 85}')

    @patch("requests.get")
    def test_query_telemetry_null_recent_events_raises(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = '{"success": true, "recent_events": null}'
        mock_response.json.return_value = {"success": True, "recent_events": None}
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.IP: "198.51.100.24"})
        self.assertEqual(ctx.exception.data, '{"success": true, "recent_events": null}')

    @patch("requests.get")
    def test_query_telemetry_invalid_ip(self, mock_get):
        with self.assertRaises(PluginException):
            self.action.run({Input.IP: "not-an-ip/../admin"})
        mock_get.assert_not_called()

    @patch("requests.get")
    def test_query_telemetry_404_raises(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = '{"error":"Endpoint Not Found"}'
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.IP: "198.51.100.24"})
        self.assertEqual(ctx.exception.data, '{"error":"Endpoint Not Found"}')

    @patch("requests.get")
    def test_query_telemetry_non_json_200(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "not json"
        mock_response.json.side_effect = ValueError("Invalid JSON")
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.IP: "198.51.100.24"})
        self.assertEqual(ctx.exception.data, "not json")

    @patch("requests.get")
    def test_query_telemetry_unexpected_list_body(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "[]"
        mock_response.json.return_value = []
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.IP: "198.51.100.24"})
        self.assertEqual(ctx.exception.data, "[]")

    @patch("requests.get")
    def test_query_telemetry_request_exception(self, mock_get):
        mock_get.side_effect = requests.exceptions.Timeout("read timed out")

        with self.assertRaises(PluginException) as ctx:
            self.action.run({Input.IP: "198.51.100.24"})
        self.assertIn("read timed out", ctx.exception.data)
