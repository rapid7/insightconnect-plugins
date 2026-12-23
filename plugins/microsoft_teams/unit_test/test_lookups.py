import logging
import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import Mock, patch

from icon_microsoft_teams.util.azure_ad_utils import get_group_id_from_name, get_user_info
from icon_microsoft_teams.util.teams_utils import get_channels_from_microsoft, get_teams_from_microsoft
from insightconnect_plugin_runtime.exceptions import PluginException
from parameterized import parameterized

from util import MockConnection

LOGGER = logging.getLogger("test logger")
TEAMS_FILTER = "resourceProvisioningOptions/Any(x:x eq 'Team')"


def mock_response(value: list) -> Mock:
    response = Mock(status_code=200, text="response text")
    response.json.return_value = {"value": value}
    return response


@patch("requests.get")
class TestLookups(TestCase):
    @parameterized.expand(
        [
            (
                "user",
                get_user_info,
                ["o'brien@example.com"],
                {"userPrincipalName": "o'brien@example.com"},
                "userPrincipalName eq 'o''brien@example.com'",
            ),
            ("group", get_group_id_from_name, ["O'Brien"], {"displayName": "O'Brien"}, "displayName eq 'O''Brien'"),
            (
                "team",
                get_teams_from_microsoft,
                ["O'Brien"],
                {"displayName": "O'Brien"},
                f"{TEAMS_FILTER} and displayName eq 'O''Brien'",
            ),
            (
                "channel",
                get_channels_from_microsoft,
                ["team-id", "O'Brien", True],
                {"displayName": "O'Brien"},
                "displayName eq 'O''Brien'",
            ),
        ]
    )
    def test_filter_escapes_single_quote(
        self, mock_get: Mock, _name: str, lookup, args: list, returned: dict, expected_filter: str
    ) -> None:
        mock_get.return_value = mock_response([{"id": "1", **returned}])
        lookup(LOGGER, MockConnection(), *args)
        mock_get.assert_called_once()
        self.assertEqual(mock_get.call_args.kwargs.get("params"), {"$filter": expected_filter})

    @parameterized.expand(
        [
            (
                "user",
                get_user_info,
                "alice@example.com",
                {"userPrincipalName": "bob@example.com"},
                "The server did not send back any results, but the get users call was successful.",
            ),
            (
                "group",
                get_group_id_from_name,
                "Alice",
                {"displayName": "Bob"},
                "Get group id was successful, but the server did not return any results.",
            ),
            ("team", get_teams_from_microsoft, "Alice", {"displayName": "Bob"}, "Team Alice was not found."),
        ]
    )
    def test_non_matching_result_is_refused(
        self, mock_get: Mock, _name: str, lookup, value: str, returned: dict, expected_cause: str
    ) -> None:
        mock_get.return_value = mock_response([{"id": "1", **returned}])
        with self.assertRaises(PluginException) as context:
            lookup(LOGGER, MockConnection(), value)
        self.assertEqual(context.exception.cause, expected_cause)

    @parameterized.expand(
        [
            (
                "user",
                get_user_info,
                "alice@example.com",
                {"id": "1", "userPrincipalName": "Alice@Example.com"},
                {"id": "1", "userPrincipalName": "Alice@Example.com"},
            ),
            ("group", get_group_id_from_name, "alice", {"id": "1", "displayName": "Alice"}, "1"),
            (
                "team",
                get_teams_from_microsoft,
                "alice",
                {"id": "1", "displayName": "Alice"},
                [{"id": "1", "displayName": "Alice"}],
            ),
        ]
    )
    def test_match_ignores_case(self, mock_get: Mock, _name: str, lookup, value: str, returned: dict, expected) -> None:
        mock_get.return_value = mock_response(
            [{"id": "0", "displayName": "Other", "userPrincipalName": "other"}, returned]
        )
        self.assertEqual(lookup(LOGGER, MockConnection(), value), expected)
