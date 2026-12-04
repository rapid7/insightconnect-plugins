import logging
import os
import sys
import threading
from unittest import TestCase
from unittest.mock import patch

import requests
from insightconnect_plugin_runtime.exceptions import ConnectionTestException, PluginException
from parameterized import parameterized

sys.path.append(os.path.abspath("../"))
from fake_microsoft import GRAPH, FakeMicrosoft, FakeResponse
from icon_azure_ad_admin.connection.connection import Connection
from icon_azure_ad_admin.connection.schema import Input

DEFAULT_TENANT = "6c1b2d9e-8a4f-4f0e-9d3b-5a7c1e2f3a4b"
SECOND_GUID = "11111111-2222-3333-4444-555555555555"
SUBSIDIARY = "subsidiary.com"
OTHER = "anothercompany.com"


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def connect(allowed=None, tenant: str = DEFAULT_TENANT) -> Connection:
    """Connect the way the SDK does. No token is requested until a tenant has been resolved."""
    connection = Connection()
    connection.logger = logging.getLogger("connection logger")
    params = {
        Input.TENANT_ID: tenant,
        Input.APPLICATION_ID: "app_id",
        Input.APPLICATION_SECRET: {"secretKey": "app_secret"},
    }
    if allowed is not None:
        params[Input.ALLOWED_TENANTS] = allowed
    connection.connect(params)
    return connection


class TestDefaultTenantAuthentication(TestCase):
    def test_connect_does_not_request_a_token(self):
        fake = FakeMicrosoft()
        with patch("requests.post", side_effect=fake.post):
            connect()
        self.assertEqual(fake.token_requests, [])

    def test_first_use_authenticates_against_default_tenant_with_v1_flow(self):
        fake = FakeMicrosoft()
        connection = connect()
        with patch("requests.post", side_effect=fake.post):
            connection.get_auth_token()
        self.assertEqual(len(fake.token_requests), 1)
        request = fake.token_requests[0]
        self.assertEqual(request["url"], f"https://login.microsoftonline.com/{DEFAULT_TENANT}/oauth2/token")
        self.assertEqual(
            request["data"],
            {
                "grant_type": "client_credentials",
                "client_id": "app_id",
                "resource": "https://graph.microsoft.com",
                "client_secret": "app_secret",
            },
        )
        self.assertIsNotNone(request["timeout"])

    def test_existing_connection_parameters_without_allowed_tenants_still_connect(self):
        connection = connect(allowed=None)
        self.assertEqual(connection.allowed_tenants, frozenset())
        self.assertEqual(connection.tenant, DEFAULT_TENANT)

    def test_get_auth_token_without_arguments_is_unchanged_public_api(self):
        fake = FakeMicrosoft()
        connection = connect()
        with patch("requests.post", side_effect=fake.post):
            token = connection.get_auth_token()
            self.assertEqual(connection.get_auth_token(), token)
        self.assertEqual(token, f"token-{DEFAULT_TENANT}-1")
        self.assertEqual(Connection.get_headers(token)["Authorization"], f"Bearer {token}")
        self.assertEqual(len(fake.token_requests), 1)  # second call served from the connection

    def test_failed_default_authentication_raises_and_names_tenant(self):
        fake = FakeMicrosoft(consented=set())
        connection = connect()
        with patch("requests.post", side_effect=fake.post):
            with self.assertRaises(PluginException) as ctx:
                connection.get_auth_token()
        self.assertIn(DEFAULT_TENANT, ctx.exception.cause)

    def test_connection_test_checks_default_tenant_credentials(self):
        fake = FakeMicrosoft()
        connection = connect()
        with patch("requests.post", side_effect=fake.post):
            self.assertEqual(connection.test(), {"success": True})
        self.assertEqual([r["tenant"] for r in fake.token_requests], [DEFAULT_TENANT])
        fake.consented = set()
        connection = connect()
        with patch("requests.post", side_effect=fake.post):
            with self.assertRaises(ConnectionTestException):
                connection.test()


class TestOneTokenPerStep(TestCase):
    """The override replaces the connection tenant before any token is requested."""

    def setUp(self):
        self.fake = FakeMicrosoft()
        self.connection = connect(allowed=[SUBSIDIARY])
        for patcher in (
            patch("requests.post", side_effect=self.fake.post),
            patch("requests.request", side_effect=self.fake.request),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_override_requests_only_the_override_tenants_token(self):
        self.connection.graph_request("GET", "/users/a", tenant_override=SUBSIDIARY)
        self.connection.graph_request("GET", "/users/b", tenant_override=SUBSIDIARY)
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [SUBSIDIARY])

    def test_no_override_requests_only_the_default_tenants_token(self):
        self.connection.graph_request("GET", "/users/a")
        self.connection.graph_request("GET", "/users/b")
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [DEFAULT_TENANT])

    def test_rejected_override_requests_no_token_at_all(self):
        with self.assertRaises(PluginException):
            self.connection.graph_request("GET", "/users/a", tenant_override="notallowed.com")
        self.assertEqual(self.fake.token_requests, [])


class TestTenantResolution(TestCase):
    def setUp(self):
        self.fake = FakeMicrosoft()
        self.connection = connect(allowed=[SUBSIDIARY.upper(), SECOND_GUID, "  "])

    def test_no_override_uses_connection_tenant(self):
        for value in (None, "", "   "):
            self.assertEqual(self.connection.resolve_tenant(value), DEFAULT_TENANT)

    def test_override_equal_to_default_is_allowed_without_allowlist(self):
        connection = connect(allowed=[])
        self.assertEqual(connection.resolve_tenant(DEFAULT_TENANT.upper()), DEFAULT_TENANT)

    def test_domain_override_of_a_guid_default_tenant_needs_the_allowlist(self):
        # The plugin cannot know that a domain belongs to the connection's tenant GUID
        connection = connect(allowed=[])
        with self.assertRaises(PluginException):
            connection.resolve_tenant("company.onmicrosoft.com")
        connection = connect(allowed=["company.onmicrosoft.com"])
        self.assertEqual(connection.resolve_tenant("company.onmicrosoft.com"), "company.onmicrosoft.com")

    @parameterized.expand(
        [
            ("domain", SUBSIDIARY, SUBSIDIARY),
            ("domain_case", "Subsidiary.COM", SUBSIDIARY),
            ("guid", SECOND_GUID, SECOND_GUID),
        ]
    )
    def test_allowlisted_override(self, _name, override, expected):
        self.assertEqual(self.connection.resolve_tenant(override), expected)

    def test_override_not_in_allowlist_is_rejected(self):
        with self.assertRaises(PluginException) as ctx:
            self.connection.resolve_tenant(OTHER)
        self.assertIn(OTHER, ctx.exception.cause)
        self.assertIn("not permitted", ctx.exception.cause)

    def test_empty_allowlist_rejects_non_default_override(self):
        for allowed in (None, []):
            connection = connect(allowed=allowed)
            with self.assertRaises(PluginException):
                connection.resolve_tenant(SUBSIDIARY)

    @parameterized.expand(
        [
            ("url", "https://evil.com"),
            ("path", "evil.com/x"),
            ("name", "azure_tenant"),
            ("injection", "evil.com\r\nX: y"),
        ]
    )
    def test_invalid_override_is_rejected_before_any_request(self, _name, override):
        with patch("requests.post", side_effect=self.fake.post):
            with self.assertRaises(PluginException) as ctx:
                self.connection.resolve_tenant(override)
        self.assertIn("Tenant Override", ctx.exception.cause)
        self.assertEqual(self.fake.token_requests, [])

    def test_invalid_allowed_tenant_entry_fails_connect(self):
        with self.assertRaises(PluginException) as ctx:
            connect(allowed=[SUBSIDIARY, "https://evil.com"])
        self.assertIn("Allowed Tenants", ctx.exception.cause)

    def test_resolution_does_not_change_connection_state(self):
        self.connection.resolve_tenant(SUBSIDIARY)
        self.assertEqual(self.connection.tenant, DEFAULT_TENANT)
        self.assertIsNone(self.connection._token)


class TestTenantAuthentication(TestCase):
    def setUp(self):
        self.fake = FakeMicrosoft(consented={DEFAULT_TENANT, SUBSIDIARY, SECOND_GUID})
        self.connection = connect(allowed=[SUBSIDIARY, SECOND_GUID, OTHER])
        self.post = patch("requests.post", side_effect=self.fake.post)
        self.post.start()
        self.addCleanup(self.post.stop)

    @parameterized.expand([("domain", SUBSIDIARY), ("guid", SECOND_GUID)])
    def test_override_authenticates_against_that_tenant_with_same_credentials(self, _name, tenant):
        token = self.connection.get_auth_token(tenant)
        request = self.fake.token_requests[-1]
        self.assertEqual(request["url"], f"https://login.microsoftonline.com/{tenant}/oauth2/token")
        self.assertEqual(request["data"]["client_id"], "app_id")
        self.assertEqual(request["data"]["client_secret"], "app_secret")
        self.assertEqual(request["data"]["grant_type"], "client_credentials")
        self.assertEqual(request["data"]["resource"], "https://graph.microsoft.com")
        self.assertTrue(token.startswith(f"token-{tenant}-"))

    def test_missing_consent_in_secondary_tenant_fails_naming_tenant_and_does_not_fall_back(self):
        with self.assertRaises(PluginException) as ctx:
            self.connection.get_auth_token(OTHER)
        self.assertIn(OTHER, ctx.exception.cause)
        self.assertIn("AADSTS700016", ctx.exception.data)
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [OTHER])  # no default-tenant attempt

    def test_graph_request_with_failed_override_makes_no_graph_call(self):
        with patch("requests.request", side_effect=self.fake.request):
            with self.assertRaises(PluginException):
                self.connection.graph_request("GET", "/users/x", tenant_override=OTHER)
        self.assertEqual(self.fake.graph_requests, [])

    def test_failed_override_does_not_poison_default_tenant(self):
        with self.assertRaises(PluginException):
            self.connection.get_auth_token(OTHER)
        self.assertEqual(self.connection.get_auth_token(), f"token-{DEFAULT_TENANT}-1")

    def test_unreachable_login_service_names_tenant(self):
        with patch("requests.post", side_effect=requests.exceptions.ConnectTimeout("boom secret?")):
            with self.assertRaises(PluginException) as ctx:
                self.connection.get_auth_token(SUBSIDIARY)
        self.assertIn(SUBSIDIARY, ctx.exception.cause)
        self.assertNotIn("app_secret", str(ctx.exception.data))

    def test_malformed_token_response_is_a_plugin_exception(self):
        with patch("requests.post", return_value=FakeResponse(200, {"no_token": True})):
            with self.assertRaises(PluginException) as ctx:
                self.connection.get_auth_token(SUBSIDIARY)
        self.assertIn(SUBSIDIARY, ctx.exception.cause)


class TestTokenReuse(TestCase):
    def test_token_is_reused_for_the_same_tenant_in_any_case(self):
        fake = FakeMicrosoft()
        connection = connect(allowed=[SUBSIDIARY])
        with patch("requests.post", side_effect=fake.post):
            first = connection.get_auth_token(SUBSIDIARY)
            again = connection.get_auth_token("SUBSIDIARY.com")
        self.assertEqual(first, again)
        self.assertEqual(len(fake.token_requests), 1)

    def test_a_token_is_never_returned_for_a_different_tenant(self):
        fake = FakeMicrosoft()
        connection = connect(allowed=[SUBSIDIARY, OTHER])
        with patch("requests.post", side_effect=fake.post):
            sequence = [None, SUBSIDIARY, OTHER, None, OTHER, SUBSIDIARY, SUBSIDIARY]
            expected = [DEFAULT_TENANT, SUBSIDIARY, OTHER, DEFAULT_TENANT, OTHER, SUBSIDIARY, SUBSIDIARY]
            for override, tenant in zip(sequence, expected):
                self.assertTrue(connection.get_auth_token(override).startswith(f"token-{tenant}-"))

    def test_token_expires_using_microsoft_lifetime_minus_safety_margin(self):
        clock = FakeClock()
        fake = FakeMicrosoft(expires_in="3600")
        connection = connect(allowed=[SUBSIDIARY])
        with patch("requests.post", side_effect=fake.post), patch("time.monotonic", clock):
            connection.get_auth_token(SUBSIDIARY)
            clock.now += 3600 - 300 - 1  # still outside the safety margin
            connection.get_auth_token(SUBSIDIARY)
            self.assertEqual(len(fake.token_requests), 1)
            clock.now += 2  # now within 300s of expiry
            connection.get_auth_token(SUBSIDIARY)
        self.assertEqual(len(fake.token_requests), 2)

    def test_short_lifetime_from_microsoft_is_respected(self):
        clock = FakeClock()
        fake = FakeMicrosoft(expires_in="900")
        connection = connect(allowed=[SUBSIDIARY])
        with patch("requests.post", side_effect=fake.post), patch("time.monotonic", clock):
            connection.get_auth_token(SUBSIDIARY)
            clock.now += 599
            connection.get_auth_token(SUBSIDIARY)
            self.assertEqual(len(fake.token_requests), 1)
            clock.now += 2
            connection.get_auth_token(SUBSIDIARY)
        self.assertEqual(len(fake.token_requests), 2)

    @parameterized.expand([("missing", None), ("garbage", "soon"), ("empty", "")])
    def test_missing_or_invalid_lifetime_falls_back_to_one_hour_minus_margin(self, _name, expires_in):
        clock = FakeClock()
        fake = FakeMicrosoft(expires_in=expires_in)
        connection = connect()
        with patch("requests.post", side_effect=fake.post), patch("time.monotonic", clock):
            connection.get_auth_token()
            clock.now += 3299
            connection.get_auth_token()
            self.assertEqual(len(fake.token_requests), 1)
            clock.now += 2
            connection.get_auth_token()
        self.assertEqual(len(fake.token_requests), 2)

    def test_lifetime_shorter_than_margin_is_never_reused(self):
        fake = FakeMicrosoft(expires_in="120")
        connection = connect(allowed=[SUBSIDIARY])
        with patch("requests.post", side_effect=fake.post):
            connection.get_auth_token(SUBSIDIARY)
            connection.get_auth_token(SUBSIDIARY)
        self.assertEqual(len(fake.token_requests), 2)

    def test_reconnect_discards_token_and_allowlist(self):
        fake = FakeMicrosoft()
        connection = connect(allowed=[SUBSIDIARY])
        with patch("requests.post", side_effect=fake.post):
            connection.get_auth_token(SUBSIDIARY)
            self.assertIsNotNone(connection._token)
            connection.connect(
                {
                    Input.TENANT_ID: DEFAULT_TENANT,
                    Input.APPLICATION_ID: "app_id",
                    Input.APPLICATION_SECRET: {"secretKey": "app_secret"},
                }
            )
            self.assertIsNone(connection._token)
            with self.assertRaises(PluginException):
                connection.get_auth_token(SUBSIDIARY)  # no longer allowed after reconnect without the allowlist


class TestGraphRequest(TestCase):
    def setUp(self):
        self.fake = FakeMicrosoft()
        self.connection = connect(allowed=[SUBSIDIARY])
        for patcher in (
            patch("requests.post", side_effect=self.fake.post),
            patch("requests.request", side_effect=self.fake.request),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_url_has_no_tenant_segment_and_token_selects_tenant(self):
        self.connection.graph_request("GET", "/users/john@company.com")
        self.connection.graph_request("GET", "users/jane@subsidiary.com", tenant_override=SUBSIDIARY)
        first, second = self.fake.graph_requests
        self.assertEqual(first["url"], f"{GRAPH}/users/john@company.com")
        self.assertEqual(second["url"], f"{GRAPH}/users/jane@subsidiary.com")
        self.assertTrue(first["token"].startswith(f"token-{DEFAULT_TENANT}-"))
        self.assertTrue(second["token"].startswith(f"token-{SUBSIDIARY}-"))

    def test_timeout_is_always_set_and_can_be_overridden(self):
        self.connection.graph_request("GET", "/users/a")
        self.connection.graph_request("GET", "/users/a", timeout=5)
        self.assertEqual(self.fake.graph_requests[0]["timeout"], 60)
        self.assertEqual(self.fake.graph_requests[1]["timeout"], 5)

    def test_extra_headers_are_added_but_authorization_cannot_be_replaced(self):
        headers = {"ConsistencyLevel": "eventual", "Authorization": "Bearer attacker"}
        self.connection.graph_request("GET", "/users/a", headers=headers)
        sent = self.fake.graph_requests[0]
        self.assertEqual(sent["headers"]["ConsistencyLevel"], "eventual")
        self.assertEqual(sent["token"], f"token-{DEFAULT_TENANT}-1")
        self.assertEqual(headers["Authorization"], "Bearer attacker")  # caller's dict is not mutated

    def test_does_not_mutate_connection_tenant(self):
        self.connection.graph_request("GET", "/users/a", tenant_override=SUBSIDIARY)
        self.assertEqual(self.connection.tenant, DEFAULT_TENANT)
        self.connection.graph_request("GET", "/users/a")
        self.assertTrue(self.fake.graph_requests[-1]["token"].startswith(f"token-{DEFAULT_TENANT}-"))

    @parameterized.expand(
        [
            ("other_host", "https://evil.example.com/v1.0/users"),
            ("http", "http://graph.microsoft.com/v1.0/users"),
            ("userinfo_trick", "https://graph.microsoft.com@evil.example.com/v1.0/users"),
            ("subdomain_trick", "https://graph.microsoft.com.evil.example.com/v1.0/users"),
            ("port", "https://graph.microsoft.com:8443/v1.0/users"),
            ("other_scheme", "ftp://graph.microsoft.com/v1.0/users"),
        ]
    )
    def test_absolute_urls_must_be_microsoft_graph(self, _name, url):
        with self.assertRaises(PluginException):
            self.connection.graph_request("GET", url)
        self.assertEqual(self.fake.graph_requests, [])

    def test_graph_next_link_is_allowed(self):
        self.connection.graph_request("GET", f"{GRAPH}/devices?$skiptoken=abc")
        self.assertEqual(self.fake.graph_requests[0]["url"], f"{GRAPH}/devices?$skiptoken=abc")

    def test_401_refreshes_token_once_and_retries_for_same_tenant(self):
        token = self.connection.get_auth_token(SUBSIDIARY)
        self.fake.force_401_for.add(token)
        response = self.connection.graph_request("GET", "/users/a", tenant_override=SUBSIDIARY)
        self.assertEqual(response.status_code, 200)
        graph = self.fake.graph_requests
        self.assertEqual(len(graph), 2)
        self.assertEqual(graph[0]["token"], token)
        self.assertNotEqual(graph[1]["token"], token)
        self.assertTrue(graph[1]["token"].startswith(f"token-{SUBSIDIARY}-"))
        self.assertEqual([r["tenant"] for r in self.fake.token_requests], [SUBSIDIARY, SUBSIDIARY])

    def test_persistent_401_raises_naming_tenant_and_retries_only_once(self):
        with patch("requests.request", return_value=FakeResponse(401, {"error": "invalid"})) as mocked:
            with self.assertRaises(PluginException) as ctx:
                self.connection.graph_request("POST", "/users/a/revokeSignInSessions", tenant_override=SUBSIDIARY)
        self.assertEqual(mocked.call_count, 2)
        self.assertIn(SUBSIDIARY, ctx.exception.cause)

    def test_non_401_errors_are_returned_without_retry(self):
        with patch("requests.request", return_value=FakeResponse(403, {"error": "forbidden"})) as mocked:
            response = self.connection.graph_request("PATCH", "/users/a", json={})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(mocked.call_count, 1)


class TestConcurrency(TestCase):
    def test_parallel_requests_for_different_tenants_never_use_another_tenants_token(self):
        tenants = [SUBSIDIARY, OTHER, SECOND_GUID, None]
        expected_tenant = {f"t{index}": tenant or DEFAULT_TENANT for index, tenant in enumerate(tenants)}
        fake = FakeMicrosoft()
        connection = connect(allowed=[SUBSIDIARY, OTHER, SECOND_GUID])
        errors = []
        barrier = threading.Barrier(len(tenants) * 5)

        def worker(label, tenant):
            try:
                barrier.wait(timeout=10)
                for _ in range(10):
                    connection.graph_request("GET", f"/users/{label}", tenant_override=tenant)
            except Exception as error:  # pylint: disable=broad-except
                errors.append(error)

        with patch("requests.post", side_effect=fake.post), patch("requests.request", side_effect=fake.request):
            threads = [
                threading.Thread(target=worker, args=(f"t{index}", tenant))
                for index, tenant in enumerate(tenants)
                for _ in range(5)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)
        self.assertEqual(errors, [])
        self.assertEqual(len(fake.graph_requests), len(threads) * 10)
        for call in fake.graph_requests:
            label = call["url"].rsplit("/", 1)[1]
            self.assertTrue(call["token"].startswith(f"token-{expected_tenant[label]}-"), (label, call["token"]))
        self.assertEqual(connection.tenant, DEFAULT_TENANT)

    def test_a_slow_tenant_does_not_block_another(self):
        fake = FakeMicrosoft()
        connection = connect(allowed=[SUBSIDIARY, OTHER])
        release, started = threading.Event(), threading.Event()
        original_post = fake.post

        def slow_post(url, **kwargs):
            if f"/{SUBSIDIARY}/" in url:
                started.set()
                release.wait(timeout=10)
            return original_post(url, **kwargs)

        outcome = {}
        with patch("requests.post", side_effect=slow_post):
            slow = threading.Thread(target=lambda: outcome.setdefault("slow", connection.get_auth_token(SUBSIDIARY)))
            slow.start()
            self.assertTrue(started.wait(timeout=10))
            other = connection.get_auth_token(OTHER)  # completes while the subsidiary request is still waiting
            self.assertIn(OTHER, other)
            self.assertNotIn("slow", outcome)
            release.set()
            slow.join(timeout=10)
        self.assertIn(SUBSIDIARY, outcome["slow"])


class TestSecretsAreNotLogged(TestCase):
    def test_logs_and_errors_contain_no_secret_or_token(self):
        fake = FakeMicrosoft(consented={DEFAULT_TENANT, SUBSIDIARY})
        with self.assertLogs(level="DEBUG") as logs:
            logging.getLogger("connection logger").info("start")
            connection = connect(allowed=[SUBSIDIARY, OTHER])
            with patch("requests.post", side_effect=fake.post), patch("requests.request", side_effect=fake.request):
                token = connection.get_auth_token(SUBSIDIARY)
                fake.force_401_for.add(token)
                connection.graph_request("GET", "/users/a", tenant_override=SUBSIDIARY)
                with self.assertRaises(PluginException) as ctx:
                    connection.get_auth_token(OTHER)
        output = (
            "\n".join(logs.output) + str(ctx.exception.cause) + str(ctx.exception.assistance) + str(ctx.exception.data)
        )
        self.assertNotIn("app_secret", output)
        for issued in fake.valid_tokens | {token}:
            self.assertNotIn(issued, output)
