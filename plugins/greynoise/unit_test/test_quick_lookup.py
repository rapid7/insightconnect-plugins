import logging
from unittest import TestCase, mock

from icon_greynoise.actions.quick_lookup import QuickLookup
from insightconnect_plugin_runtime.exceptions import PluginException

from util import MockConnection, mocked_requests_get


class TestQuickLookup(TestCase):
    @mock.patch("greynoise.GreyNoise.quick", side_effect=mocked_requests_get)
    def test_quick_lookup(self, mock_get):
        log = logging.getLogger("Test")
        test_quick = QuickLookup()
        test_quick.connection = MockConnection()
        test_quick.logger = log

        working_params = {"ip_address": "quick_lookup"}
        results = test_quick.run(working_params)
        expected = {
            "ip": "1.2.3.4",
            "internet_scanner_intelligence": {
                "found": True,
                "classification": "malicious",
            },
            "business_service_intelligence": {"found": False, "trust_level": "1"},
        }

        self.assertNotEqual({}, results, "returns non - empty results")
        self.assertEqual(expected, results)

    @mock.patch("greynoise.GreyNoise.quick", return_value=[])
    def test_quick_lookup_fails_when_the_sdk_returns_nothing(self, _mock_get):
        # The SDK filters out private, documentation-range, IPv6 and malformed addresses and returns an empty list
        for ip_address in ("10.0.0.1", "198.51.100.7", "2001:db8::1", "not-an-ip"):
            with self.subTest(ip_address=ip_address):
                test_quick = QuickLookup()
                test_quick.connection = MockConnection()
                test_quick.logger = logging.getLogger("Test")

                with self.assertRaises(PluginException) as context:
                    test_quick.run({"ip_address": ip_address})

                self.assertEqual(f"Input does not appear to be valid: {ip_address}.", context.exception.cause)
                self.assertEqual("Please provide a valid public IPv4 address.", context.exception.assistance)
