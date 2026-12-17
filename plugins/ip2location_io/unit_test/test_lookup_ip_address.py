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

    def test_lookup_ipv6(self, mock_get):
        actual = self.action.run({"address": "2001:4860:4860::8888"})
        self.assertEqual(Util.read_file_to_dict("expected/lookup_ipv6.json.exp"), actual)
        validate(actual, self.action.output.schema)

    def test_lookup_strips_whitespace(self, mock_get):
        self.action.run({"address": " 8.8.8.8 "})
        self.assertEqual({"ip": "8.8.8.8"}, mock_get.call_args.kwargs["params"])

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

    def test_lookup_server_error(self, mock_get):
        with self.assertRaises(PluginException) as context:
            self.action.run({"address": "198.51.100.2"})
        self.assertEqual(PluginException.causes[PluginException.Preset.SERVER_ERROR], context.exception.cause)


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
