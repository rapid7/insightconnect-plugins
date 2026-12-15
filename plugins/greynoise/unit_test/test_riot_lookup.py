import logging
from unittest import TestCase, mock

from icon_greynoise.actions.riot_lookup import RiotLookup

from test_ip_lookup import ip_response
from util import MockConnection


class TestRiotLookup(TestCase):
    @mock.patch("greynoise.GreyNoise.ip", side_effect=ip_response)
    def test_riot_lookup_maps_ip_lookup_to_legacy_output(self, mock_get):
        action = RiotLookup()
        action.connection = MockConnection()
        action.logger = logging.getLogger("Test")

        results = action.run({"ip_address": "1.2.3.4"})

        expected = {
            "ip": "1.2.3.4",
            "riot": True,
            "description": "Acme Inc is an example service.",
            "name": "Acme Inc",
            "category": "public_dns",
            "explanation": "This IP provides a common business service.",
            "last_updated": "2024-01-01",
            "reference": "https://example.com",
            "trust_level": "1",
            "viz_url": "https://viz.greynoise.io/ip/1.2.3.4",
        }

        self.assertEqual(expected, results)
        self.assertEqual("1.2.3.4", mock_get.call_args.args[0])
        self.assertNotIn("internet_scanner_intelligence", results)
        self.assertNotIn("business_service_intelligence", results)

    @mock.patch("greynoise.GreyNoise.ip", return_value={"ip": "1.2.3.4"})
    def test_riot_lookup_not_riot(self, _mock_get):
        action = RiotLookup()
        action.connection = MockConnection()
        action.logger = logging.getLogger("Test")

        results = action.run({"ip_address": "1.2.3.4"})

        self.assertEqual({"ip": "1.2.3.4", "riot": False}, results)
