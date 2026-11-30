import json
import logging
import os
from unittest import TestCase, mock

from greynoise.exceptions import RateLimitError, RequestFailure
from icon_greynoise.actions.ip_lookup import IpLookup
from insightconnect_plugin_runtime.exceptions import PluginException

from util import MockConnection, read_file_to_string


def ip_response(*_args, **_kwargs):
    return json.loads(
        read_file_to_string(
            os.path.join(os.path.dirname(__file__), "payloads/ip_lookup.json")
        )
    )


class TestIpLookup(TestCase):
    @mock.patch("greynoise.GreyNoise.ip", side_effect=ip_response)
    def test_ip_lookup(self, mock_get):
        log = logging.getLogger("Test")
        test_ip = IpLookup()
        test_ip.connection = MockConnection()
        test_ip.logger = log

        working_params = {"ip_address": "1.2.3.4"}
        results = test_ip.run(working_params)
        payload = ip_response()
        expected = {
            "ip": "1.2.3.4",
            "viz_url": "https://viz.greynoise.io/ip/1.2.3.4",
            "internet_scanner_intelligence": payload["internet_scanner_intelligence"],
            "business_service_intelligence": payload["business_service_intelligence"],
        }

        self.assertNotEqual({}, results, "returns non - empty results")
        self.assertEqual(expected, results)
        self.assertEqual(mock_get.call_args.args[0], "1.2.3.4")

    def _action(self):
        action = IpLookup()
        action.connection = MockConnection()
        action.logger = logging.getLogger("Test")
        return action

    @mock.patch(
        "greynoise.GreyNoise.ip", side_effect=RateLimitError("too many requests")
    )
    def test_ip_lookup_rate_limit(self, _mock_get):
        with self.assertRaises(PluginException) as context:
            self._action().run({"ip_address": "1.2.3.4"})

        self.assertEqual("GreyNoise API rate limit exceeded.", context.exception.cause)
        self.assertEqual("Wait and try again.", context.exception.assistance)
        self.assertEqual("too many requests", context.exception.data)

    @mock.patch(
        "greynoise.GreyNoise.ip", side_effect=RequestFailure(500, "server error")
    )
    def test_ip_lookup_request_failure(self, _mock_get):
        with self.assertRaises(PluginException) as context:
            self._action().run({"ip_address": "1.2.3.4"})

        self.assertEqual(
            "API responded with ERROR: 500 - server error.", context.exception.cause
        )
        self.assertEqual(
            "Please check error and try again.", context.exception.assistance
        )

    @mock.patch("greynoise.GreyNoise.ip", side_effect=ValueError("Invalid IP address"))
    def test_ip_lookup_invalid_ip(self, _mock_get):
        with self.assertRaises(PluginException) as context:
            self._action().run({"ip_address": "not-an-ip"})

        self.assertEqual(
            "Input does not appear to be valid: not-an-ip. Error Message: Invalid IP address",
            context.exception.cause,
        )
        self.assertEqual(
            "Please provide a valid public IPv4 address.", context.exception.assistance
        )
