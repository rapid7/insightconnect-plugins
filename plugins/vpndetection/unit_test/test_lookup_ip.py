import json
import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import Mock, patch

from insightconnect_plugin_runtime.exceptions import PluginException
from jsonschema import validate
from parameterized import parameterized

from icon_vpndetection.actions.lookup_ip import LookupIp
from util import API_KEY, MockResponse, Util


@patch("requests.request", side_effect=Util.mock_request)
class TestLookupIp(TestCase):
    def test_isp_proxy(self, mock_request: Mock) -> None:
        action = Util.default_connector(LookupIp())
        actual = action.run({"address": "198.51.100.10"})
        self.assertTrue(actual["is_ispproxy"])
        self.assertEqual("Acme Proxies", actual["ispproxy"]["provider_name"])
        self.assertEqual("high", actual["ispproxy"]["confidence"])
        self.assertFalse(actual["partial"])
        validate(actual, action.output.schema)

    def test_answer_without_isp_proxy_flag_is_partial(self, mock_request: Mock) -> None:
        # An answer from before the API sent is_ispproxy, which must not read as false.
        answer = Util.read_file_to_dict("responses/lookup_full.json.resp")
        del answer["is_ispproxy"], answer["ispproxy"]
        mock_request.side_effect = lambda *args, **kwargs: MockResponse(200, text=json.dumps(answer))
        actual = Util.default_connector(LookupIp()).run({"address": "188.42.45.201"})
        self.assertNotIn("is_ispproxy", actual)
        self.assertTrue(actual["partial"])

    @parameterized.expand(
        [
            ["tor_exit_partial", "185.220.101.1", "expected/lookup_partial.json.exp"],
            ["vpn_full", "188.42.45.201", "expected/lookup_full.json.exp"],
            ["bogon", "10.0.0.1", "expected/lookup_bogon.json.exp"],
            ["address_with_spaces", " 185.220.101.1 ", "expected/lookup_partial.json.exp"],
        ]
    )
    def test_lookup_ip(self, mock_request: Mock, _name: str, address: str, expected: str) -> None:
        action = Util.default_connector(LookupIp())
        actual = action.run({"address": address})
        self.assertEqual(Util.read_file_to_dict(expected), actual)
        validate(actual, action.output.schema)

    def test_key_sent_as_bearer_header_not_in_url(self, mock_request: Mock) -> None:
        Util.default_connector(LookupIp()).run({"address": "188.42.45.201"})
        args, kwargs = mock_request.call_args
        self.assertEqual(f"Bearer {API_KEY}", kwargs["headers"]["Authorization"])
        self.assertEqual("https://api.vpndetection.io/188.42.45.201", args[1])

    def test_no_key_fails_without_a_request(self, mock_request: Mock) -> None:
        with self.assertRaises(PluginException) as context:
            Util.default_connector(LookupIp(), "").run({"address": "185.220.101.1"})
        self.assertEqual("No VPNDetection API key is set.", context.exception.cause)
        mock_request.assert_not_called()

    def test_answer_without_covered_flags_is_partial(self, mock_request: Mock) -> None:
        actual = Util.default_connector(LookupIp()).run({"address": "185.220.101.1"})
        self.assertTrue(actual["partial"])
        self.assertTrue(actual["is_tor"])
        self.assertNotIn("is_hosting", actual)

    def test_answer_without_vpn_flag_leaves_it_unknown(self, mock_request: Mock) -> None:
        # An answer can leave out is_vpn, which must not read as false.
        action = Util.default_connector(LookupIp())
        actual = action.run({"address": "185.220.101.3"})
        self.assertNotIn("is_vpn", actual)
        self.assertTrue(actual["partial"])
        self.assertTrue(actual["is_tor"])
        validate(actual, action.output.schema)

    @parameterized.expand(
        [
            ["invalid_address", API_KEY, "not-an-ip", "'not-an-ip' is not a valid IP address."],
            ["invalid_key", "wrong-key", "185.220.101.1", PluginException.causes[PluginException.Preset.API_KEY]],
            ["rate_limited", API_KEY, "198.51.100.7", PluginException.causes[PluginException.Preset.RATE_LIMIT]],
            ["quota_used", API_KEY, "198.51.100.6", "The organization's VPNDetection quota is used until it resets."],
            ["scope_id", API_KEY, "fe80::1%a?b=c#d", "'fe80::1%a?b=c#d' is not a valid IP address."],
            ["server_error", API_KEY, "198.51.100.8", PluginException.causes[PluginException.Preset.SERVER_ERROR]],
            ["not_json", API_KEY, "198.51.100.9", PluginException.causes[PluginException.Preset.INVALID_JSON]],
        ]
    )
    def test_lookup_ip_error(self, mock_request: Mock, _name: str, api_key: str, address: str, cause: str) -> None:
        action = Util.default_connector(LookupIp(), api_key)
        with self.assertRaises(PluginException) as context:
            action.run({"address": address})
        self.assertEqual(cause, context.exception.cause)

    def test_invalid_address_makes_no_request(self, mock_request: Mock) -> None:
        with self.assertRaises(PluginException):
            Util.default_connector(LookupIp()).run({"address": "999.1.1.1"})
        mock_request.assert_not_called()
