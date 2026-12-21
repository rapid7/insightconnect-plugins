import logging
import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import MagicMock, patch

from icon_azure_ad_admin.actions.add_user_to_group import AddUserToGroup
from icon_azure_ad_admin.actions.remove_user_from_group import RemoveUserFromGroup
from icon_azure_ad_admin.util.get_group import get_group
from insightconnect_plugin_runtime.exceptions import PluginException
from parameterized import parameterized

from util import Util

NAME_WITH_CLAUSE = "x' or displayName eq 'Admins"
ADMINS = {"id": "admins_id", "displayName": "Admins"}


def groups_reply(groups: list) -> MagicMock:
    mocked = MagicMock(status_code=200, text=str(groups))
    mocked.json.return_value = {"value": groups}
    return mocked


def token_reply() -> MagicMock:
    mocked = MagicMock(status_code=200)
    mocked.json.return_value = {"access_token": "token", "expires_in": 3600}
    return mocked


@patch("requests.post", return_value=token_reply())
class TestGetGroup(TestCase):
    def setUp(self) -> None:
        self.connection = Util.build_connection()

    @parameterized.expand(
        [
            ("plain", "Finance", "displayName eq 'Finance'"),
            ("single_quote", "O'Brien Team", "displayName eq 'O''Brien Team'"),
            ("quote_and_clause", NAME_WITH_CLAUSE, "displayName eq 'x'' or displayName eq ''Admins'"),
        ]
    )
    @patch("requests.request")
    def test_filter_escapes_single_quote(
        self, _name: str, group_name: str, expected_filter: str, mock_request: MagicMock, _mock_post: MagicMock
    ) -> None:
        mock_request.return_value = groups_reply([{"id": "group_id", "displayName": group_name}])

        get_group(self.connection, group_name)

        self.assertEqual(mock_request.call_args.kwargs["params"], {"$filter": expected_filter})

    @parameterized.expand(
        [
            ("exact", "Finance", [{"id": "finance_id", "displayName": "Finance"}]),
            ("case_differs", "finance", [{"id": "finance_id", "displayName": "Finance"}]),
            ("first_does_not_match", "Finance", [ADMINS, {"id": "finance_id", "displayName": "Finance"}]),
        ]
    )
    @patch("requests.request")
    def test_returns_group_with_requested_name(
        self, _name: str, group_name: str, groups: list, mock_request: MagicMock, _mock_post: MagicMock
    ) -> None:
        mock_request.return_value = groups_reply(groups)

        group = get_group(self.connection, group_name)

        self.assertEqual(group["id"], "finance_id")

    @parameterized.expand(
        [
            ("other_group", NAME_WITH_CLAUSE, [ADMINS]),
            ("no_group", "Finance", []),
        ]
    )
    @patch("requests.request")
    def test_group_with_other_name_is_refused(
        self, _name: str, group_name: str, groups: list, mock_request: MagicMock, _mock_post: MagicMock
    ) -> None:
        mock_request.return_value = groups_reply(groups)

        with self.assertRaises(PluginException) as context:
            get_group(self.connection, group_name)

        self.assertEqual(context.exception.cause, f"Group with name {group_name} was not found")
        self.assertEqual(context.exception.assistance, f"Please check that {group_name} exists.")

    @parameterized.expand([("add", AddUserToGroup), ("remove", RemoveUserFromGroup)])
    @patch("requests.request")
    def test_membership_unchanged_when_group_has_other_name(
        self, _name: str, action_class: type, mock_request: MagicMock, _mock_post: MagicMock
    ) -> None:
        mock_request.return_value = groups_reply([ADMINS])
        action = action_class()
        action.connection = self.connection
        action.logger = logging.getLogger("action logger")

        with self.assertRaises(PluginException):
            action.run({"group_name": NAME_WITH_CLAUSE, "user_id": "jane@example.com"})

        # Only the group lookup is sent: no user lookup and no membership change
        self.assertEqual(mock_request.call_count, 1)
        self.assertEqual(mock_request.call_args.kwargs["method"], "GET")
        self.assertTrue(mock_request.call_args.kwargs["url"].endswith("/groups"))
