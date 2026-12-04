import logging
import os
import sys
from unittest import TestCase
from unittest.mock import patch

import requests
from insightconnect_plugin_runtime.exceptions import PluginException
from parameterized import parameterized

sys.path.append(os.path.abspath("../"))
from fake_microsoft import GRAPH, FakeMicrosoft
from icon_azure_ad_admin.actions.add_user_to_group import AddUserToGroup
from icon_azure_ad_admin.actions.add_user_to_groups_by_id import AddUserToGroupsById
from icon_azure_ad_admin.actions.change_user_password import ChangeUserPassword
from icon_azure_ad_admin.actions.create_user import CreateUser
from icon_azure_ad_admin.actions.delete_device import DeleteDevice
from icon_azure_ad_admin.actions.disable_device import DisableDevice
from icon_azure_ad_admin.actions.disable_user_account import DisableUserAccount
from icon_azure_ad_admin.actions.enable_device import EnableDevice
from icon_azure_ad_admin.actions.enable_user_account import EnableUserAccount
from icon_azure_ad_admin.actions.force_user_to_change_password import ForceUserToChangePassword
from icon_azure_ad_admin.actions.get_device import GetDevice
from icon_azure_ad_admin.actions.get_group_by_name import GetGroupByName
from icon_azure_ad_admin.actions.get_user_info import GetUserInfo
from icon_azure_ad_admin.actions.get_user_memberships import GetUserMemberships
from icon_azure_ad_admin.actions.list_group_members import ListGroupMembers
from icon_azure_ad_admin.actions.remove_user_from_group import RemoveUserFromGroup
from icon_azure_ad_admin.actions.revoke_sign_in_sessions import RevokeSignInSessions
from icon_azure_ad_admin.actions.search_device import SearchDevice
from icon_azure_ad_admin.actions.update_user_info import UpdateUserInfo
from icon_azure_ad_admin.connection.schema import Input as ConnectionInput
from test_connection_multitenant import DEFAULT_TENANT, connect

SUBSIDIARY = "subsidiary.com"
GUEST_UPN = "jane_subsidiary.com#EXT#@company.onmicrosoft.com"
ENCODED_GUEST_UPN = "jane_subsidiary.com%23EXT%23@company.onmicrosoft.com"

# (action class, parameters without the tenant override)
ACTIONS = [
    (AddUserToGroup, {"group_name": "g", "user_id": "jane@subsidiary.com"}),
    (AddUserToGroupsById, {"group_id": ["g1", "g2"], "user_id": "jane@subsidiary.com"}),
    (ChangeUserPassword, {"user_id": "jane@subsidiary.com", "new_password": "Pa55word!"}),
    (
        CreateUser,
        {
            "display_name": "Jane",
            "mail_nickname": "jane",
            "user_principal_name": "jane@subsidiary.com",
            "notify_from": "admin@subsidiary.com",
            "notify_recipient": "boss@subsidiary.com",
            "account_enabled": True,
        },
    ),
    (DeleteDevice, {"deviceId": "dev-1"}),
    (DisableDevice, {"deviceId": "dev-1"}),
    (DisableUserAccount, {"user_id": "jane@subsidiary.com"}),
    (EnableDevice, {"deviceId": "dev-1"}),
    (EnableUserAccount, {"user_id": "jane@subsidiary.com"}),
    (ForceUserToChangePassword, {"user_id": "jane@subsidiary.com"}),
    (GetDevice, {"deviceId": "dev-1"}),
    (GetGroupByName, {"name": "g"}),
    (GetUserInfo, {"user_id": "jane@subsidiary.com"}),
    (GetUserMemberships, {"user_id": "jane@subsidiary.com"}),
    (ListGroupMembers, {"group_id": "g1"}),
    (RemoveUserFromGroup, {"group_name": "g", "user_id": "jane@subsidiary.com"}),
    (RevokeSignInSessions, {"user_id": "jane@subsidiary.com"}),
    (SearchDevice, {"search": "x"}),
    (UpdateUserInfo, {"user_id": "jane@subsidiary.com", "city": "Boston"}),
]
ACTION_IDS = [[action.__name__, action, params] for action, params in ACTIONS]


class ActionTestCase(TestCase):
    def setUp(self):
        self.fake = FakeMicrosoft()
        self.connection = connect(allowed=[SUBSIDIARY])
        for patcher in (
            patch("requests.post", side_effect=self.fake.post),
            patch("requests.request", side_effect=self.fake.request),
            patch("time.sleep"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def build(self, action_class):
        action = action_class()
        action.connection = self.connection
        action.logger = logging.getLogger("action logger")
        return action

    def tokens_used(self):
        return {call["token"] for call in self.fake.graph_requests}


class TestEveryActionHonoursTenantOverride(ActionTestCase):
    def test_every_action_exposes_the_tenant_override_input(self):
        self.assertEqual(len(ACTIONS), 19)
        for action_class, _ in ACTIONS:
            action = self.build(action_class)
            self.assertIn("tenant_override", action.input.schema["properties"], action_class.__name__)
            self.assertNotIn("tenant_override", action.input.schema.get("required", []), action_class.__name__)

    @parameterized.expand(ACTION_IDS)
    def test_override_sends_every_request_with_the_override_tenants_token(self, _name, action_class, params):
        self.build(action_class).run({**params, "tenant_override": SUBSIDIARY})
        self.assertTrue(self.fake.graph_requests)
        self.assertEqual(len(self.tokens_used()), 1, "lookup and action must use the same tenant's token")
        (token,) = self.tokens_used()
        self.assertTrue(token.startswith(f"token-{SUBSIDIARY}-"), token)
        # One token per step, for the override tenant only: the connection tenant is never authenticated
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [SUBSIDIARY])

    @parameterized.expand(ACTION_IDS)
    def test_without_override_every_request_uses_the_connection_tenant(self, _name, action_class, params):
        self.build(action_class).run(dict(params))
        self.assertTrue(self.fake.graph_requests)
        self.assertEqual(self.tokens_used(), {f"token-{DEFAULT_TENANT}-1"})
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [DEFAULT_TENANT])

    @parameterized.expand(ACTION_IDS)
    def test_blank_override_is_the_same_as_no_override(self, _name, action_class, params):
        self.build(action_class).run({**params, "tenant_override": "  "})
        self.assertEqual(self.tokens_used(), {f"token-{DEFAULT_TENANT}-1"})

    @parameterized.expand(ACTION_IDS)
    def test_disallowed_override_is_rejected_without_any_graph_call(self, _name, action_class, params):
        with self.assertRaises(PluginException) as ctx:
            self.build(action_class).run({**params, "tenant_override": "notallowed.com"})
        self.assertIn("notallowed.com", ctx.exception.cause)
        self.assertEqual(self.fake.graph_requests, [])

    @parameterized.expand(ACTION_IDS)
    def test_override_when_connection_has_no_allowlist_is_rejected(self, _name, action_class, params):
        self.connection = connect(allowed=[])
        with self.assertRaises(PluginException):
            self.build(action_class).run({**params, "tenant_override": SUBSIDIARY})
        self.assertEqual(self.fake.graph_requests, [])

    @parameterized.expand(ACTION_IDS)
    def test_no_request_url_contains_a_tenant_segment(self, _name, action_class, params):
        self.build(action_class).run({**params, "tenant_override": SUBSIDIARY})
        for call in self.fake.graph_requests:
            path = call["url"][len(GRAPH) :]
            self.assertTrue(path.startswith(("/users", "/groups", "/devices")), call["url"])
            self.assertNotIn(SUBSIDIARY, path.split("/")[1])
            self.assertNotIn(DEFAULT_TENANT, call["url"])

    @parameterized.expand(ACTION_IDS)
    def test_authentication_failure_in_override_tenant_does_not_fall_back(self, _name, action_class, params):
        self.fake.consented = {DEFAULT_TENANT}
        with self.assertRaises(PluginException) as ctx:
            self.build(action_class).run({**params, "tenant_override": SUBSIDIARY})
        self.assertIn(SUBSIDIARY, ctx.exception.cause)
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [SUBSIDIARY])
        self.assertEqual(self.fake.graph_requests, [])


class TestResponseActionsForOriginalAccount(ActionTestCase):
    """The Active Response scenario: act on jane@subsidiary.com in her home tenant."""

    def test_revoke_sign_in_sessions_targets_original_upn_in_home_tenant(self):
        result = self.build(RevokeSignInSessions).run({"user_id": "jane@subsidiary.com", "tenant_override": SUBSIDIARY})
        self.assertEqual(result, {"success": True})
        (call,) = self.fake.graph_requests
        self.assertEqual(call["method"], "POST")
        self.assertEqual(call["url"], f"{GRAPH}/users/jane@subsidiary.com/revokeSignInSessions")
        self.assertTrue(call["token"].startswith(f"token-{SUBSIDIARY}-"))

    def test_disable_and_enable_patch_account_enabled_in_home_tenant(self):
        self.build(DisableUserAccount).run({"user_id": "jane@subsidiary.com", "tenant_override": SUBSIDIARY})
        self.build(EnableUserAccount).run({"user_id": "jane@subsidiary.com", "tenant_override": SUBSIDIARY})
        disable, enable = self.fake.graph_requests
        self.assertEqual((disable["method"], disable["json"]), ("PATCH", {"accountEnabled": False}))
        self.assertEqual((enable["method"], enable["json"]), ("PATCH", {"accountEnabled": True}))
        for call in (disable, enable):
            self.assertEqual(call["url"], f"{GRAPH}/users/jane@subsidiary.com")
            self.assertTrue(call["token"].startswith(f"token-{SUBSIDIARY}-"))

    def test_get_user_info_runs_both_lookups_in_the_override_tenant(self):
        result = self.build(GetUserInfo).run({"user_id": "jane@subsidiary.com", "tenant_override": SUBSIDIARY})
        self.assertEqual(result["user_information"]["accountEnabled"], True)
        urls = [call["url"] for call in self.fake.graph_requests]
        self.assertEqual(
            urls,
            [
                f"{GRAPH}/users/jane@subsidiary.com?$expand=manager",
                f"{GRAPH}/users/jane@subsidiary.com?$select=accountEnabled",
            ],
        )
        self.assertEqual(len(self.tokens_used()), 1)

    def test_group_actions_resolve_user_and_modify_group_in_the_same_tenant(self):
        self.build(AddUserToGroup).run(
            {"group_name": "g", "user_id": "jane@subsidiary.com", "tenant_override": SUBSIDIARY}
        )
        self.assertEqual(len(self.tokens_used()), 1)
        post = [c for c in self.fake.graph_requests if c["method"] == "POST"][0]
        self.assertEqual(post["url"], f"{GRAPH}/groups/group-1/members/$ref")
        self.assertEqual(post["json"], {"@odata.id": f"{GRAPH}/users/user-object-id"})

    def test_different_tenants_in_sequence_never_reuse_tokens(self):
        self.build(RevokeSignInSessions).run({"user_id": "john@company.com"})
        self.build(RevokeSignInSessions).run({"user_id": "jane@subsidiary.com", "tenant_override": SUBSIDIARY})
        self.build(RevokeSignInSessions).run({"user_id": "john@company.com"})
        tokens = [call["token"] for call in self.fake.graph_requests]
        self.assertTrue(tokens[0].startswith(f"token-{DEFAULT_TENANT}-"))
        self.assertTrue(tokens[1].startswith(f"token-{SUBSIDIARY}-"))
        self.assertTrue(tokens[2].startswith(f"token-{DEFAULT_TENANT}-"))

    def test_failed_action_response_from_override_tenant_is_not_retried_in_default_tenant(self):
        with patch("requests.request", return_value=requests_response(403)) as mocked:
            with self.assertRaises(PluginException):
                self.build(DisableUserAccount).run({"user_id": "jane@subsidiary.com", "tenant_override": SUBSIDIARY})
        self.assertEqual(mocked.call_count, 1)
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [SUBSIDIARY])


def requests_response(status_code):
    from fake_microsoft import FakeResponse

    return FakeResponse(status_code, {"error": {"code": "Authorization_RequestDenied"}})


class TestUserIdentifierHandling(ActionTestCase):
    @parameterized.expand(
        [
            ("native_upn", "john@company.com", "john@company.com"),
            ("object_id", "08290005-23ba-46b4-a377-b381d651a2fb", "08290005-23ba-46b4-a377-b381d651a2fb"),
            ("raw_guest_upn", GUEST_UPN, ENCODED_GUEST_UPN),
            ("encoded_guest_upn", ENCODED_GUEST_UPN, ENCODED_GUEST_UPN),
        ]
    )
    def test_user_actions_send_one_correct_path_segment(self, _name, user_id, expected_segment):
        for action_class in (RevokeSignInSessions, DisableUserAccount, EnableUserAccount, ForceUserToChangePassword):
            self.fake.graph_requests.clear()
            self.build(action_class).run({"user_id": user_id})
            (call,) = self.fake.graph_requests
            self.assertTrue(call["url"].startswith(f"{GRAPH}/users/{expected_segment}"), call["url"])
            prepared = requests.Request(call["method"], call["url"]).prepare()
            self.assertEqual(prepared.url, call["url"])  # no fragment truncation, no double encoding
            self.assertNotIn("%25", call["url"])

    @parameterized.expand(
        [
            ("native_upn", "john@company.com", "john@company.com"),
            ("raw_guest_upn", GUEST_UPN, ENCODED_GUEST_UPN),
            ("encoded_guest_upn", ENCODED_GUEST_UPN, ENCODED_GUEST_UPN),
        ]
    )
    def test_lookup_and_memberships_encode_the_same_way(self, _name, user_id, expected_segment):
        self.build(GetUserInfo).run({"user_id": user_id})
        self.build(GetUserMemberships).run({"user_id": user_id})
        self.build(UpdateUserInfo).run({"user_id": user_id, "city": "x"})
        for call in self.fake.graph_requests:
            self.assertTrue(call["url"].startswith(f"{GRAPH}/users/{expected_segment}"), call["url"])

    def test_raw_and_pre_encoded_guest_upn_produce_identical_requests(self):
        self.build(RevokeSignInSessions).run({"user_id": GUEST_UPN})
        self.build(RevokeSignInSessions).run({"user_id": ENCODED_GUEST_UPN})
        first, second = self.fake.graph_requests
        self.assertEqual(first["url"], second["url"])
        self.assertEqual(first["url"], f"{GRAPH}/users/{ENCODED_GUEST_UPN}/revokeSignInSessions")

    def test_send_mail_sender_is_encoded_as_a_single_segment(self):
        action = self.build(CreateUser)
        action.send_message("{}", "a/b@company.com")
        self.assertEqual(self.fake.graph_requests[0]["url"], f"{GRAPH}/users/a%2Fb@company.com/sendMail")


class TestPaginationAndNextLinks(ActionTestCase):
    def test_user_supplied_next_link_to_other_hosts_is_rejected(self):
        with self.assertRaises(PluginException):
            self.build(GetUserMemberships).run(
                {"user_id": "a@b.com", "next_link": "https://evil.example.com/v1.0/users/a/memberOf"}
            )
        self.assertEqual(self.fake.graph_requests, [])

    def test_graph_next_link_is_followed_with_the_override_tenants_token(self):
        self.build(GetUserMemberships).run(
            {
                "user_id": "a@b.com",
                "tenant_override": SUBSIDIARY,
                "next_link": f"{GRAPH}/users/a@b.com/memberOf?$skiptoken=2",
            }
        )
        (call,) = self.fake.graph_requests
        self.assertEqual(call["url"], f"{GRAPH}/users/a@b.com/memberOf?$skiptoken=2")
        self.assertTrue(call["token"].startswith(f"token-{SUBSIDIARY}-"))
        self.assertEqual(call["headers"]["ConsistencyLevel"], "eventual")

    def test_in_flight_next_link_from_a_previous_plugin_version_is_still_accepted(self):
        legacy = f"{GRAPH}/{DEFAULT_TENANT}/users/a@b.com/memberOf?$skiptoken=2"
        self.build(GetUserMemberships).run({"user_id": "a@b.com", "next_link": legacy})
        self.assertEqual(self.fake.graph_requests[0]["url"], legacy)

    def test_search_device_and_group_members_page_in_the_override_tenant(self):
        pages = {
            f"{GRAPH}/devices": {"value": [{"id": "1"}], "@odata.nextLink": f"{GRAPH}/devices?$skiptoken=p2"},
            f"{GRAPH}/devices?$skiptoken=p2": {"value": [{"id": "2"}]},
        }
        original = self.fake.request

        def paged(method=None, url=None, **kwargs):
            response = original(method=method, url=url, **kwargs)
            if url in pages and response.status_code != 401:
                from fake_microsoft import FakeResponse

                return FakeResponse(200, pages[url])
            return response

        with patch("requests.request", side_effect=paged):
            result = self.build(SearchDevice).run({"tenant_override": SUBSIDIARY})
        self.assertEqual([d["id"] for d in result["devices"]], ["1", "2"])
        self.assertEqual(len(self.tokens_used()), 1)
        self.assertTrue(self.tokens_used().pop().startswith(f"token-{SUBSIDIARY}-"))


class TestConnectionVersioning(TestCase):
    def test_new_connection_input_is_optional(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed")

        with open(os.path.join(os.path.dirname(__file__), "..", "plugin.spec.yaml"), encoding="utf-8") as spec_file:
            spec = yaml.safe_load(spec_file)
        allowed = spec["connection"][ConnectionInput.ALLOWED_TENANTS]
        self.assertFalse(allowed["required"])
        self.assertEqual(allowed["type"], "[]string")
        required = [name for name, value in spec["connection"].items() if value.get("required")]
        self.assertEqual(sorted(required), ["application_id", "application_secret", "tenant_id"])
        for name, action in spec["actions"].items():
            override = action["input"]["tenant_override"]
            self.assertFalse(override["required"], name)
            self.assertEqual(override["type"], "string", name)
        self.assertNotIn("tenant_override", spec["triggers"]["risk_detection"].get("input", {}))
