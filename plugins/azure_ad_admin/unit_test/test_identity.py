import os
import sys
from unittest import TestCase

import requests
from insightconnect_plugin_runtime.exceptions import PluginException
from parameterized import parameterized

sys.path.append(os.path.abspath("../"))
from icon_azure_ad_admin.util.identity import encode_user_identifier

GUEST_UPN = "jane_other-tenant.example.com#EXT#@example.onmicrosoft.com"
ENCODED_GUEST_UPN = "jane_other-tenant.example.com%23EXT%23@example.onmicrosoft.com"


class TestIdentity(TestCase):
    @parameterized.expand(
        [
            ("native_upn", "john@example.com", "john@example.com"),
            ("object_id", "00000000-0000-0000-0000-000000000002", "00000000-0000-0000-0000-000000000002"),
            ("raw_guest_upn", GUEST_UPN, ENCODED_GUEST_UPN),
            ("already_encoded_guest_upn", ENCODED_GUEST_UPN, ENCODED_GUEST_UPN),
            (
                "lowercase_percent_escapes",
                "jane_other-tenant.example.com%23ext%23@example.onmicrosoft.com",
                "jane_other-tenant.example.com%23ext%23@example.onmicrosoft.com",
            ),
            ("encoded_at_sign", "john%40example.com", "john@example.com"),
            ("surrounding_whitespace", "  john@example.com ", "john@example.com"),
            ("apostrophe_upn", "o'brien@example.com", "o%27brien@example.com"),
            ("slash_cannot_add_path_segments", "a/b@example.com", "a%2Fb@example.com"),
            ("encoded_slash_stays_one_segment", "a%2Fb@example.com", "a%2Fb@example.com"),
            ("question_mark_cannot_start_query", "a?b@example.com", "a%3Fb@example.com"),
        ]
    )
    def test_encode(self, _name: str, value: str, expected: str) -> None:
        self.assertEqual(encode_user_identifier(value), expected)

    def test_raw_and_encoded_guest_upns_are_identical(self) -> None:
        self.assertEqual(encode_user_identifier(GUEST_UPN), encode_user_identifier(ENCODED_GUEST_UPN))

    def test_never_double_encodes(self) -> None:
        once = encode_user_identifier(GUEST_UPN)
        self.assertEqual(encode_user_identifier(once), once)
        self.assertNotIn("%25", once)

    @parameterized.expand([("raw", GUEST_UPN), ("encoded", ENCODED_GUEST_UPN), ("native", "john@example.com")])
    def test_requests_sends_the_path_unchanged(self, _name: str, value: str) -> None:
        # requests must neither treat '#' as a fragment nor re-encode the '%' of an escape
        url = f"https://graph.microsoft.com/v1.0/users/{encode_user_identifier(value)}/revokeSignInSessions"
        prepared = requests.Request("POST", url).prepare()
        self.assertEqual(prepared.url, url)
        self.assertTrue(prepared.url.endswith("/revokeSignInSessions"))

    @parameterized.expand(
        [("empty", ""), ("blank", "   "), ("dot", "."), ("dotdot", ".."), ("encoded_dotdot", "%2E%2E")]
    )
    def test_rejects_unusable_identifiers(self, _name: str, value: str) -> None:
        with self.assertRaises(PluginException):
            encode_user_identifier(value)
