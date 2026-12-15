import logging
from unittest import TestCase, mock

from icon_greynoise.actions.context_lookup import ContextLookup

from test_ip_lookup import ip_response
from util import MockConnection


class TestContextLookup(TestCase):
    @mock.patch("greynoise.GreyNoise.ip", side_effect=ip_response)
    def test_context_lookup_maps_ip_lookup_to_legacy_output(self, mock_get):
        action = ContextLookup()
        action.connection = MockConnection()
        action.logger = logging.getLogger("Test")

        results = action.run({"ip_address": "1.2.3.4"})

        expected = {
            "ip": "1.2.3.4",
            "seen": True,
            "first_seen": "2019-07-29T00:00:00+00:00",
            "last_seen": "2024-11-04T00:00:00+00:00",
            "tags": ["Acme Inc"],
            "actor": "Acme Inc",
            "spoofable": False,
            "classification": "benign",
            "cve": ["CVE-2021-38645"],
            "bot": False,
            "vpn": False,
            "metadata": {
                "asn": "AS12345",
                "category": "hosting",
                "city": "Berlin",
                "country": "Germany",
                "country_code": "DE",
                "organization": "Acme Inc",
                "os": "Linux",
                "rdns": "scanner.example.io",
                "region": "Berlin",
                "tor": False,
                "destination_countries": ["Australia"],
                "source_country": "Germany",
                "source_country_code": "DE",
            },
            "raw_data": {
                "hassh": [{"fingerprint": "abcdefg1234567", "port": 22}],
                "ja3": [{"fingerprint": "abcdefg1234567", "port": 22}],
                "scan": [{"port": 22, "protocol": "TCP"}],
                "web": {
                    "paths": ["/favicon.ico"],
                    "useragents": ["Microsoft WinRM Client"],
                },
            },
            "viz_url": "https://viz.greynoise.io/ip/1.2.3.4",
        }

        self.assertEqual(expected, results)
        self.assertEqual("1.2.3.4", mock_get.call_args.args[0])
        # Only legacy outputs are returned
        self.assertNotIn("internet_scanner_intelligence", results)
        self.assertNotIn("business_service_intelligence", results)

    @mock.patch("greynoise.GreyNoise.ip", return_value={"ip": "1.2.3.4"})
    def test_context_lookup_not_seen(self, _mock_get):
        action = ContextLookup()
        action.connection = MockConnection()
        action.logger = logging.getLogger("Test")

        results = action.run({"ip_address": "1.2.3.4"})

        self.assertEqual(False, results["seen"])
        self.assertEqual("1.2.3.4", results["ip"])
        self.assertNotIn("viz_url", results)
