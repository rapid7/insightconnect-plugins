import logging
import os
import sys
from unittest import TestCase
from unittest.mock import MagicMock, patch

from insightconnect_plugin_runtime.exceptions import PluginException
from jsonschema.validators import validate
from parameterized import parameterized

sys.path.append(os.path.abspath("../"))

from icon_azure_ad_admin.actions.disable_user_account import DisableUserAccount
from icon_azure_ad_admin.actions.get_user_info import GetUserInfo
from icon_azure_ad_admin.actions.get_user_memberships import GetUserMemberships
from icon_azure_ad_admin.actions.remove_user_from_group import RemoveUserFromGroup
from icon_azure_ad_admin.connection.connection import Connection
from icon_azure_ad_admin.connection.schema import Input as ConnectionInput

from util import Util

DEFAULT_TENANT = "azuretenant.example.com"
OTHER_TENANT = "other-tenant.example.com"
OTHER_GUID = "00000000-0000-0000-0000-000000000003"
GRAPH = "https://graph.microsoft.com/v1.0"
GUEST_UPN = "jane_other-tenant.example.com#EXT#@example.onmicrosoft.com"


def response(status_code: int, payload: dict | None = None) -> MagicMock:
    mocked = MagicMock(status_code=status_code, text=str(payload or ""))
    mocked.json.return_value = payload or {}
    return mocked


def token_reply(token: str = "token") -> MagicMock:
    return response(200, {"access_token": token, "expires_in": 3600})


def graph_reply(**kwargs: str) -> MagicMock:
    # Answer the lookups the group action makes, and accept the final delete
    url = kwargs["url"]
    if url.endswith("/groups"):
        return response(200, {"value": [{"id": "group_id"}]})
    if "/users/" in url:
        return response(200, {"id": "user_id", "accountEnabled": True})
    return response(204)


class TestTenantOverride(TestCase):
    def setUp(self) -> None:
        self.connection = Util.build_connection(DEFAULT_TENANT, [OTHER_TENANT, OTHER_GUID])
        self.action = DisableUserAccount()
        self.action.connection = self.connection
        self.action.logger = logging.getLogger("action logger")
        self.params = {"user_id": "jane@example.com"}

    @patch("requests.post", return_value=token_reply("default_token"))
    @patch("requests.request", return_value=response(204))
    def test_no_override_uses_connection_tenant(self, mock_request: MagicMock, mock_post: MagicMock) -> None:
        result = self.action.run(self.params)
        validate(result, self.action.output.schema)

        # The token comes from the connection tenant
        self.assertEqual(
            mock_post.call_args.args[0], f"https://login.microsoftonline.com/{DEFAULT_TENANT}/oauth2/token"
        )

        # The tenant is chosen by the token, so it does not appear in the URL
        self.assertEqual(mock_request.call_args.kwargs["url"], f"{GRAPH}/users/jane@example.com")
        self.assertEqual(mock_request.call_args.kwargs["headers"]["Authorization"], "Bearer default_token")

    @parameterized.expand(
        [
            # Domain of an allowed tenant
            ("domain", OTHER_TENANT, OTHER_TENANT),
            # Tenant ID in capitals is sent in lowercase
            ("guid", OTHER_GUID.upper(), OTHER_GUID),
        ]
    )
    @patch("requests.post", return_value=token_reply("other_token"))
    @patch("requests.request", side_effect=graph_reply)
    def test_override_authenticates_every_call_against_override_tenant(
        self, _name: str, override: str, expected_tenant: str, mock_request: MagicMock, mock_post: MagicMock
    ) -> None:
        action = RemoveUserFromGroup()
        action.connection = self.connection
        action.logger = self.action.logger

        # This action makes three Graph calls, and each one must use a token for the override tenant
        result = action.run({"group_name": "group", "user_id": "jane@example.com", "tenant_override": override})
        validate(result, action.output.schema)

        self.assertEqual(mock_request.call_count, 3)
        self.assertEqual(mock_post.call_count, 3)
        for call in mock_post.call_args_list:
            self.assertEqual(call.args[0], f"https://login.microsoftonline.com/{expected_tenant}/oauth2/token")
        for call in mock_request.call_args_list:
            self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer other_token")

    @parameterized.expand(
        [
            # Valid tenant that is not in Allowed Tenants
            ("not_allowed", "other.example.com"),
            # Not a tenant ID or domain
            ("url", "https://other-host.example.com/x"),
            ("path", "other-host.example.com/oauth2"),
        ]
    )
    @patch("requests.post")
    @patch("requests.request")
    def test_rejected_override_makes_no_requests(
        self, _name: str, override: str, mock_request: MagicMock, mock_post: MagicMock
    ) -> None:
        # This should fail with a PluginException
        with self.assertRaises(PluginException) as context:
            self.action.run({**self.params, "tenant_override": override})

        # Nothing is sent to Microsoft, not even a login request
        self.assertIn("tenant", context.exception.cause.lower())
        mock_post.assert_not_called()
        mock_request.assert_not_called()

    @patch("requests.post")
    @patch("requests.request")
    def test_override_is_rejected_when_no_tenants_are_allowed(
        self, mock_request: MagicMock, mock_post: MagicMock
    ) -> None:
        self.action.connection = Util.build_connection(DEFAULT_TENANT)

        # This should fail with a PluginException
        with self.assertRaises(PluginException):
            self.action.run({**self.params, "tenant_override": OTHER_TENANT})

        mock_post.assert_not_called()
        mock_request.assert_not_called()

    @parameterized.expand([("empty", ""), ("spaces", "   "), ("same_as_connection", DEFAULT_TENANT.upper())])
    @patch("requests.post", return_value=token_reply())
    @patch("requests.request", return_value=response(204))
    def test_override_for_connection_tenant_uses_connection_tenant(
        self, _name: str, override: str, mock_request: MagicMock, mock_post: MagicMock
    ) -> None:
        self.action.run({**self.params, "tenant_override": override})

        self.assertEqual(
            mock_post.call_args.args[0], f"https://login.microsoftonline.com/{DEFAULT_TENANT}/oauth2/token"
        )
        mock_request.assert_called_once()

    @patch("requests.post", return_value=response(400, {"error": "invalid_tenant"}))
    @patch("requests.request")
    def test_failed_override_login_does_not_fall_back_to_connection_tenant(
        self, mock_request: MagicMock, mock_post: MagicMock
    ) -> None:
        # This should fail with a PluginException
        with self.assertRaises(PluginException) as context:
            self.action.run({**self.params, "tenant_override": OTHER_TENANT})

        # Only the override tenant was tried, and no Graph call was made with any other token
        self.assertIn(OTHER_TENANT, context.exception.cause)
        mock_post.assert_called_once()
        mock_request.assert_not_called()

    @patch("requests.post", return_value=token_reply())
    @patch("requests.request", return_value=response(200, {"accountEnabled": True}))
    def test_guest_upn_is_sent_as_one_encoded_path_segment(self, mock_request: MagicMock, mock_post: MagicMock) -> None:
        action = GetUserInfo()
        action.connection = self.connection
        action.logger = self.action.logger

        # The raw and the already encoded forms must produce the same request, which is the guest user 404 fix
        urls = []
        for user_id in (GUEST_UPN, GUEST_UPN.replace("#", "%23")):
            mock_request.reset_mock()
            action.run({"user_id": user_id})
            urls.append(mock_request.call_args_list[0].kwargs["url"])

        self.assertEqual(urls[0], urls[1])
        self.assertEqual(
            urls[0], f"{GRAPH}/users/jane_other-tenant.example.com%23EXT%23@example.onmicrosoft.com?$expand=manager"
        )

    @parameterized.expand(
        [
            # Another host
            ("other_host", "https://other-host.example.com/v1.0/users/x/memberOf"),
            # Graph host over plain http
            ("plain_http", "http://graph.microsoft.com/v1.0/users/x/memberOf"),
        ]
    )
    @patch("requests.post", return_value=token_reply())
    @patch("requests.request")
    def test_next_link_must_be_a_microsoft_graph_url(
        self, _name: str, next_link: str, mock_request: MagicMock, mock_post: MagicMock
    ) -> None:
        action = GetUserMemberships()
        action.connection = self.connection
        action.logger = self.action.logger

        # This should fail with a PluginException, so the access token is never sent to the other host
        with self.assertRaises(PluginException):
            action.run({"user_id": "jane@example.com", "next_link": next_link})

        mock_request.assert_not_called()

    def test_allowed_tenants_ignore_blank_rows_and_ignore_case(self) -> None:
        params = {
            ConnectionInput.TENANT_ID: DEFAULT_TENANT,
            ConnectionInput.APPLICATION_ID: "app_id",
            ConnectionInput.APPLICATION_SECRET: {"secretKey": "app_secret"},
            ConnectionInput.ALLOWED_TENANTS: [f" {OTHER_TENANT.upper()} ", "  "],
        }
        connection = Connection()
        connection.logger = self.action.logger
        connection.connect(params)
        self.assertEqual(connection.allowed_tenants, frozenset({OTHER_TENANT}))

    @patch("requests.post", return_value=token_reply())
    def test_connection_test_authenticates_against_connection_tenant(self, mock_post: MagicMock) -> None:
        self.assertEqual(self.connection.test(), {"success": True})
        self.assertIn(f"/{DEFAULT_TENANT}/", mock_post.call_args.args[0])
