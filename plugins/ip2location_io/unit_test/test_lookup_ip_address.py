import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import patch

import requests
from insightconnect_plugin_runtime.exceptions import PluginException
from jsonschema import validate

from icon_ip2location_io.actions.lookup_ip_address import LookupIpAddress
from util import API_KEY, Util


@patch("requests.get", side_effect=Util.mock_request)
class TestLookupIpAddress(TestCase):
    def setUp(self) -> None:
        self.action = Util.default_connector(LookupIpAddress())

    def test_lookup_ipv4_keyless(self, mock_get):
        action = Util.default_connector(LookupIpAddress(), api_key=None)
        actual = action.run({"address": "8.8.8.8"})
        self.assertEqual(Util.read_file_to_dict("expected/lookup_ipv4.json.exp"), actual)
        validate(actual, action.output.schema)
        self.assertNotIn("Authorization", mock_get.call_args.kwargs["headers"])
        self.assertEqual({"ip": "8.8.8.8"}, mock_get.call_args.kwargs["params"])

    def test_lookup_ipv4_with_key(self, mock_get):
        actual = self.action.run({"address": "8.8.8.8"})
        self.assertEqual(Util.read_file_to_dict("expected/lookup_ipv4_key.json.exp"), actual)
        validate(actual, self.action.output.schema)
        self.assertEqual(f"Bearer {API_KEY}", mock_get.call_args.kwargs["headers"]["Authorization"])
        # The key is sent in the header only, never in the query string
        self.assertEqual({"ip": "8.8.8.8"}, mock_get.call_args.kwargs["params"])
        self.assertEqual(30, mock_get.call_args.kwargs.get("timeout"))

    def test_lookup_ipv6(self, mock_get):
        actual = self.action.run({"address": "2001:4860:4860::8888"})
        self.assertEqual(Util.read_file_to_dict("expected/lookup_ipv6.json.exp"), actual)
        validate(actual, self.action.output.schema)

    def test_lookup_strips_whitespace(self, mock_get):
        self.action.run({"address": " 8.8.8.8 "})
        self.assertEqual({"ip": "8.8.8.8"}, mock_get.call_args.kwargs["params"])

    def test_lookup_empty_address(self, mock_get):
        for address in (None, "", "   ", "\t\n"):
            with self.subTest(address=address):
                with self.assertRaises(PluginException) as context:
                    self.action.run({"address": address})
                self.assertEqual("IP address is empty.", context.exception.cause)
                self.assertIn("valid IPv4 or IPv6 address", context.exception.assistance)
        mock_get.assert_not_called()

    def test_lookup_invalid_key(self, mock_get):
        action = Util.default_connector(LookupIpAddress(), api_key="BADKEY")
        with self.assertRaises(PluginException) as context:
            action.run({"address": "8.8.8.8"})
        self.assertEqual("Invalid API key.", context.exception.cause)
        self.assertIn("API key", context.exception.assistance)

    def test_lookup_invalid_ip(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "not-an-ip"})
        self.assertEqual("Invalid IP address.", context.exception.cause)

    def test_lookup_quota_exceeded(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "198.51.100.1"})
        self.assertEqual(
            "Daily quota exceeded Please register at https://www.ip2location.io to get 50,000 free queries monthly",
            context.exception.cause,
        )
        self.assertIn("limit", context.exception.assistance)

    def test_lookup_invalid_ip_assistance(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "not-an-ip"})
        self.assertIn("valid IPv4 or IPv6 address", context.exception.assistance)
        self.assertTrue(context.exception.data.startswith("HTTP 400: "))

    def test_lookup_insufficient_credits(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "198.51.100.3"})
        self.assertEqual("Insufficient credits.", context.exception.cause)
        self.assertIn("credits", context.exception.assistance)
        self.assertNotIn("valid IPv4 or IPv6 address", context.exception.assistance)
        self.assertTrue(context.exception.data.startswith("HTTP 402: "))

    def test_lookup_blocked_ip(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "198.51.100.4"})
        self.assertEqual("Your IP address has been blocked from accessing this service.", context.exception.cause)
        self.assertIn("blocked", context.exception.assistance)
        self.assertNotIn("valid IPv4 or IPv6 address", context.exception.assistance)
        self.assertTrue(context.exception.data.startswith("HTTP 403: "))

    def test_lookup_invalid_key_data(self, mock_get):
        action = Util.default_connector(LookupIpAddress(), api_key="BADKEY")
        with self.assertRaises(PluginException) as context:
            action.run({"address": "8.8.8.8"})
        self.assertTrue(context.exception.data.startswith("HTTP 401: "))
        self.assertIn("Invalid API key.", context.exception.data)

    def test_lookup_server_error(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "198.51.100.2"})
        self.assertEqual(PluginException.causes[PluginException.Preset.SERVER_ERROR], context.exception.cause)
        self.assertEqual("HTTP 502: <html>Bad Gateway</html>", context.exception.data)

    def test_lookup_non_json_forbidden(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "198.51.100.5"})
        self.assertEqual(PluginException.causes[PluginException.Preset.INVALID_JSON], context.exception.cause)
        self.assertEqual("HTTP 403: <html>Forbidden</html>", context.exception.data)

    def test_lookup_integer_coordinates(self, mock_get):
        actual = self.action.run({"address": "1.1.1.1"})
        self.assertEqual(-27, actual["latitude"])
        self.assertEqual(153, actual["longitude"])
        validate(actual, self.action.output.schema)


class TestLookupIpAddressNetwork(TestCase):
    @patch("requests.get", side_effect=requests.exceptions.Timeout("timed out"))
    def test_lookup_timeout(self, mock_get):
        action = Util.default_connector(LookupIpAddress())
        with self.assertRaises(PluginException) as context:
            action.run({"address": "8.8.8.8"})
        self.assertEqual(PluginException.causes[PluginException.Preset.TIMEOUT], context.exception.cause)

    @patch("requests.get", side_effect=requests.exceptions.ConnectionError("no route"))
    def test_lookup_connection_error(self, mock_get):
        action = Util.default_connector(LookupIpAddress())
        with self.assertRaises(PluginException) as context:
            action.run({"address": "8.8.8.8"})
        self.assertEqual(PluginException.causes[PluginException.Preset.CONNECTION_ERROR], context.exception.cause)
