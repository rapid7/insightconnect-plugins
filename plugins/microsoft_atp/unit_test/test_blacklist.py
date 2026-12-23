import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import Mock, patch

from insightconnect_plugin_runtime.exceptions import ConnectionTestException, PluginException
from komand_microsoft_atp.actions.blacklist import Blacklist
from komand_microsoft_atp.actions.blacklist.schema import Input, Output
from parameterized import parameterized

from util import (
    RESOURCE_URL,
    MockResponse,
    Util,
    mock_request_200,
    mock_request_201_invalid_json,
    mock_request_401,
    mock_request_403,
    mock_request_404,
    mock_request_500,
    mocked_request,
)


def mock_request_quoted_indicator(*args, **kwargs) -> MockResponse:
    if args[0] == "GET" and "/indicators" in args[1]:
        return MockResponse("test_blacklist_search_single_quote", 200)
    return mock_request_200(*args, **kwargs)


def indicator_calls(mock_request: Mock, method: str) -> list:
    return [call for call in mock_request.call_args_list if call.args[0] == method and "/indicators" in call.args[1]]


class TestBlacklist(TestCase):
    @classmethod
    @patch("requests.request", side_effect=mock_request_200)
    def setUpClass(cls, mock_get: Mock) -> None:
        cls.action = Util.default_connector(Blacklist())

    @patch("requests.request", side_effect=mock_request_200)
    def test_blacklist_create_indicator(self, mock_get: Mock) -> None:
        response = self.action.run(
            {
                Input.INDICATOR: "220e7d15b011d7fac48f2bd61114db1022197f7f",
                Input.INDICATOR_STATE: True,
                Input.ACTION: "AlertAndBlock",
                Input.SEVERITY: "High",
            }
        )
        self.assertIn(Output.INDICATOR_ACTION_RESPONSE, response)
        self.assertEqual(response[Output.INDICATOR_ACTION_RESPONSE]["indicatorType"], "FileSha1")
        self.assertEqual(response[Output.INDICATOR_ACTION_RESPONSE]["action"], "AlertAndBlock")

    @parameterized.expand(
        [("220e7d15b011d7fac48f2bd61114db1022197f7f",), ("220E7D15B011D7FAC48F2BD61114DB1022197F7F",)]
    )
    @patch("requests.request", side_effect=mock_request_200)
    def test_blacklist_delete_indicator(self, indicator: str, mock_request: Mock) -> None:
        response = self.action.run(
            {
                Input.INDICATOR: indicator,
                Input.INDICATOR_STATE: False,
            }
        )
        self.assertIn(Output.INDICATOR_ACTION_RESPONSE, response)
        delete_calls = indicator_calls(mock_request, "DELETE")
        self.assertEqual(len(delete_calls), 1)
        self.assertEqual(delete_calls[0].args[1], f"{RESOURCE_URL}indicators/indicator-123")

    @patch("requests.request", side_effect=mock_request_quoted_indicator)
    def test_blacklist_delete_indicator_escapes_single_quote(self, mock_request: Mock) -> None:
        self.action.run({Input.INDICATOR: "https://example.com/o'brien", Input.INDICATOR_STATE: False})
        search_calls = indicator_calls(mock_request, "GET")
        self.assertEqual(len(search_calls), 1)
        self.assertEqual(search_calls[0].args[1], f"{RESOURCE_URL}indicators")
        self.assertEqual(
            search_calls[0].kwargs["params"],
            {"$top": 1, "$filter": "indicatorValue eq 'https://example.com/o''brien'"},
        )

    @patch("requests.request", side_effect=mock_request_200)
    def test_blacklist_delete_indicator_not_matching_input(self, mock_request: Mock) -> None:
        with self.assertRaises(PluginException) as context:
            self.action.run({Input.INDICATOR: "x' or indicatorValue ne 'x", Input.INDICATOR_STATE: False})
        self.assertEqual(context.exception.cause, "Did not find indicator to delete.")
        self.assertEqual(indicator_calls(mock_request, "DELETE"), [])

    @parameterized.expand(
        [
            (mock_request_201_invalid_json, PluginException.causes[PluginException.Preset.INVALID_JSON]),
            (mock_request_401, PluginException.causes[PluginException.Preset.USERNAME_PASSWORD]),
            (mock_request_403, PluginException.causes[PluginException.Preset.API_KEY]),
            (mock_request_404, PluginException.causes[PluginException.Preset.NOT_FOUND]),
            (mock_request_500, PluginException.causes[PluginException.Preset.UNKNOWN]),
        ],
    )
    def test_blacklist_exception(self, mock_request: Mock, exception: str) -> None:
        mocked_request(mock_request)
        with self.assertRaises(ConnectionTestException) as context:
            self.action.run(
                {
                    Input.INDICATOR: "220e7d15b011d7fac48f2bd61114db1022197f7f",
                    Input.INDICATOR_STATE: True,
                    Input.ACTION: "AlertAndBlock",
                    Input.SEVERITY: "High",
                }
            )
        self.assertEqual(context.exception.cause, exception)
