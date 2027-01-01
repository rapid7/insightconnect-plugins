import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import patch

import requests
from parameterized import parameterized

from icon_zero_networks.actions.search_asset import SearchAsset
from icon_zero_networks.actions.search_asset.schema import Input, Output
from insightconnect_plugin_runtime.exceptions import APIException, PluginException

from util import BASE_URL, Util, mock_response


class TestSearchAsset(TestCase):
    def setUp(self):
        self.action = SearchAsset()
        Util.default_connector(self.action)

    def test_search_asset_returns_matching_asset_id(self):
        send, sent = Util.mock_send(200, {"assetId": "a:a:JF2xro6g"})
        with patch.object(requests.Session, "send", send):
            actual = self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual({Output.FOUND: True, Output.ASSET_ID: "a:a:JF2xro6g"}, actual)
        self.assertEqual(f"{BASE_URL}/assets/searchId?fqdn=server.domain.local", sent[0].url)
        self.assertEqual("GET", sent[0].method)
        self.assertEqual("9de5069c5afe602b2ea0a04b66beb2c0", sent[0].headers.get("Authorization"))

    def test_search_asset_trims_whitespace_from_the_fqdn(self):
        send, sent = Util.mock_send(200, {"assetId": "a:a:JF2xro6g"})
        with patch.object(requests.Session, "send", send):
            self.action.run({Input.FQDN: "  server.domain.local  "})

        self.assertEqual(f"{BASE_URL}/assets/searchId?fqdn=server.domain.local", sent[0].url)

    def test_search_asset_reports_not_found(self):
        send, _sent = Util.mock_send(404, {"error": "not found", "message": ""})
        with patch.object(requests.Session, "send", send):
            actual = self.action.run({Input.FQDN: "missing.domain.local"})

        self.assertEqual({Output.FOUND: False, Output.ASSET_ID: ""}, actual)

    @parameterized.expand([("blank", "   "), ("empty", ""), ("none", None)])
    def test_search_asset_rejects_a_missing_fqdn(self, _test_name, fqdn):
        with self.assertRaises(PluginException) as context:
            self.action.run({Input.FQDN: fqdn})

        self.assertEqual("No fully qualified domain name was provided.", context.exception.cause)

    @parameterized.expand(
        [
            ("unauthorized", 401),
            ("forbidden", 403),
            ("not_found", 404),
            ("unprocessable_entity", 422),
            ("too_many_requests", 429),
            ("server_error", 500),
            ("bad_gateway", 502),
            ("gateway_timeout", 504),
        ]
    )
    def test_search_asset_raises_on_api_errors(self, _test_name, status_code):
        send, _sent = Util.mock_send(status_code, {"error": "Error", "message": "failed"})
        with patch.object(requests.Session, "send", send):
            with self.assertRaises(APIException) as context:
                self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual(status_code, context.exception.status_code)
        self.assertIn('"message": "failed"', context.exception.data)
        self.assertNotEqual("Something unexpected occurred.", context.exception.cause)

    @parameterized.expand([("list", ["a:a:JF2xro6g"]), ("string", "a:a:JF2xro6g"), ("number", 1)])
    def test_search_asset_raises_on_a_body_that_is_not_an_object(self, _test_name, body):
        send, _sent = Util.mock_send(200, body)
        with patch.object(requests.Session, "send", send):
            with self.assertRaises(PluginException) as context:
                self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual("The Zero Networks API returned an unexpected response.", context.exception.cause)

    @parameterized.expand(
        [
            ("empty_object", {}),
            ("other_object", {"status": "ok"}),
            ("null_asset_id", {"assetId": None}),
            ("empty_asset_id", {"assetId": ""}),
            ("numeric_asset_id", {"assetId": 1}),
        ]
    )
    def test_search_asset_raises_on_a_200_without_an_asset_id(self, _test_name, body):
        send, _sent = Util.mock_send(200, body)
        with patch.object(requests.Session, "send", send):
            with self.assertRaises(PluginException) as context:
                self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual("The Zero Networks API returned an unexpected response.", context.exception.cause)
        self.assertEqual(
            "Expected an asset ID. Verify the URL connection setting and try again.", context.exception.assistance
        )

    @parameterized.expand([("ok", 200), ("no_content", 204)])
    def test_search_asset_raises_on_an_empty_body(self, _test_name, status_code):
        send, _sent = Util.mock_send(status_code, None)
        with patch.object(requests.Session, "send", send):
            with self.assertRaises(PluginException) as context:
                self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual(PluginException.causes[PluginException.Preset.INVALID_JSON], context.exception.cause)

    @parameterized.expand(
        [
            ("seconds", {"Retry-After": "30"}, "Try again after 30 seconds."),
            (
                "http_date",
                {"Retry-After": "Tue, 15 Dec 2026 15:00:00 GMT"},
                "Try again after Tue, 15 Dec 2026 15:00:00 GMT.",
            ),
            ("no_header", {}, "Try again after a short wait."),
        ]
    )
    def test_search_asset_reports_the_rate_limit(self, _test_name, headers, expected_assistance_end):
        send, _sent = Util.mock_send(429, {"error": "TooManyRequests"}, headers=headers)
        with patch.object(requests.Session, "send", send):
            with self.assertRaises(APIException) as context:
                self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual(429, context.exception.status_code)
        self.assertEqual("The Zero Networks API rate limit was exceeded.", context.exception.cause)
        self.assertTrue(context.exception.assistance.endswith(expected_assistance_end))

    def test_search_asset_logs_the_failed_request(self):
        send, _sent = Util.mock_send(502, {"error": "BadGateway"})
        with patch.object(requests.Session, "send", send):
            with self.assertLogs("connection logger", level="ERROR") as logs:
                with self.assertRaises(APIException):
                    self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual(
            [f"ERROR:connection logger:GET request to {BASE_URL}/assets/searchId failed. Status code: 502"],
            logs.output,
        )

    @parameterized.expand(
        [
            ("unknown_route", {"error": "no such api"}),
            ("other_error", {"error": "NotFound", "message": "asset not found"}),
            ("empty_body", None),
            ("list_body", ["not found"]),
        ]
    )
    def test_search_asset_raises_on_any_other_404(self, _test_name, body):
        send, _sent = Util.mock_send(404, body)
        with patch.object(requests.Session, "send", send):
            with self.assertRaises(APIException) as context:
                self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual(404, context.exception.status_code)
        self.assertEqual(
            f"The Zero Networks API returned no resource at {BASE_URL}/assets/searchId.", context.exception.cause
        )

    def test_search_asset_raises_on_a_404_that_is_not_json(self):
        def send(_session, prepared_request, **kwargs):
            response = mock_response(404, None, url=prepared_request.url)
            response.headers["Content-Type"] = "text/html"
            response._content = b"<html><body>Not Found</body></html>"
            return response

        with patch.object(requests.Session, "send", send):
            with self.assertRaises(APIException) as context:
                self.action.run({Input.FQDN: "server.domain.local"})

        self.assertEqual(404, context.exception.status_code)

    def test_search_asset_does_not_log_an_error_for_a_miss(self):
        send, _sent = Util.mock_send(404, {"error": "not found", "message": ""})
        with patch.object(requests.Session, "send", send):
            with self.assertLogs("connection logger", level="INFO") as logs:
                self.action.run({Input.FQDN: "missing.domain.local"})

        self.assertEqual(
            ["INFO:connection logger:Zero Networks found no asset for FQDN missing.domain.local"], logs.output
        )
