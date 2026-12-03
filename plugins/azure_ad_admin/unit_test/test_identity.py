import os
import sys
from unittest import TestCase

import requests
from insightconnect_plugin_runtime.exceptions import PluginException
from parameterized import parameterized

sys.path.append(os.path.abspath("../"))
from icon_azure_ad_admin.util.identity import encode_user_identifier, normalize_tenant

GUID = "6c1b2d9e-8a4f-4f0e-9d3b-5a7c1e2f3a4b"
GUEST_UPN = "jane_subsidiary.com#EXT#@company.onmicrosoft.com"
ENCODED_GUEST_UPN = "jane_subsidiary.com%23EXT%23@company.onmicrosoft.com"


class TestNormalizeTenant(TestCase):
    @parameterized.expand(
        [
            ("guid", GUID, GUID),
            ("guid_uppercase", GUID.upper(), GUID),
            ("verified_domain", "subsidiary.com", "subsidiary.com"),
            ("domain_mixed_case", "Subsidiary.COM", "subsidiary.com"),
            ("onmicrosoft", "company.onmicrosoft.com", "company.onmicrosoft.com"),
            ("surrounding_whitespace", "  subsidiary.com\n", "subsidiary.com"),
            ("punycode_tld", "example.xn--p1ai", "example.xn--p1ai"),
        ]
    )
    def test_valid(self, _name, value, expected):
        self.assertEqual(normalize_tenant(value), expected)

    @parameterized.expand(
        [
            ("empty", ""),
            ("not_a_domain", "azure_tenant"),
            ("single_label", "localhost"),
            ("url", "https://evil.example.com"),
            ("host_with_path", "evil.com/oauth2"),
            ("user_info", "user@evil.com"),
            ("port", "evil.com:8443"),
            ("query", "evil.com?x=1"),
            ("fragment", "evil.com#x"),
            ("backslash", "evil.com\\x"),
            ("inner_space", "evil .com"),
            ("crlf", "evil.com\r\nHost: x"),
            ("leading_dot", ".evil.com"),
            ("trailing_dot", "evil.com."),
            ("double_dot", "evil..com"),
            ("leading_hyphen_label", "-evil.com"),
            ("percent_encoded", "evil%2ecom"),
            ("wildcard", "*.evil.com"),
            ("not_string", None),
            ("too_long", ("a" * 63 + ".") * 4 + "com"),
            ("malformed_guid", GUID[:-1]),
        ]
    )
    def test_invalid(self, _name, value):
        with self.assertRaises(PluginException):
            normalize_tenant(value)


class TestEncodeUserIdentifier(TestCase):
    @parameterized.expand(
        [
            ("native_upn", "john@company.com", "john@company.com"),
            ("object_id", "08290005-23ba-46b4-a377-b381d651a2fb", "08290005-23ba-46b4-a377-b381d651a2fb"),
            ("raw_guest_upn", GUEST_UPN, ENCODED_GUEST_UPN),
            ("already_encoded_guest_upn", ENCODED_GUEST_UPN, ENCODED_GUEST_UPN),
            (
                "lowercase_percent_escapes",
                "jane_subsidiary.com%23ext%23@company.onmicrosoft.com",
                "jane_subsidiary.com%23ext%23@company.onmicrosoft.com",
            ),
            ("encoded_at_sign", "john%40company.com", "john@company.com"),
            ("surrounding_whitespace", "  john@company.com ", "john@company.com"),
            ("apostrophe_upn", "o'brien@company.com", "o%27brien@company.com"),
            ("slash_cannot_add_path_segments", "a/b@company.com", "a%2Fb@company.com"),
            ("encoded_slash_stays_one_segment", "a%2Fb@company.com", "a%2Fb@company.com"),
            ("question_mark_cannot_start_query", "a?b@company.com", "a%3Fb@company.com"),
        ]
    )
    def test_encode(self, _name, value, expected):
        self.assertEqual(encode_user_identifier(value), expected)

    def test_raw_and_encoded_guest_upns_are_identical(self):
        self.assertEqual(encode_user_identifier(GUEST_UPN), encode_user_identifier(ENCODED_GUEST_UPN))

    def test_never_double_encodes(self):
        once = encode_user_identifier(GUEST_UPN)
        self.assertEqual(encode_user_identifier(once), once)
        self.assertNotIn("%25", once)

    @parameterized.expand([("raw", GUEST_UPN), ("encoded", ENCODED_GUEST_UPN), ("native", "john@company.com")])
    def test_requests_sends_the_path_unchanged(self, _name, value):
        # requests must neither treat '#' as a fragment nor re-encode the '%' of an escape
        url = f"https://graph.microsoft.com/v1.0/users/{encode_user_identifier(value)}/revokeSignInSessions"
        prepared = requests.Request("POST", url).prepare()
        self.assertEqual(prepared.url, url)
        self.assertTrue(prepared.url.endswith("/revokeSignInSessions"))

    @parameterized.expand(
        [("none", None), ("empty", ""), ("blank", "   "), ("dot", "."), ("dotdot", ".."), ("encoded_dotdot", "%2E%2E")]
    )
    def test_rejects_unusable_identifiers(self, _name, value):
        with self.assertRaises(PluginException):
            encode_user_identifier(value)
