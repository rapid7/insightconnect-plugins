import logging
import os
import sys
import threading
from unittest import TestCase
from unittest.mock import patch

from insightconnect_plugin_runtime.exceptions import ConnectionTestException, PluginException
from parameterized import parameterized

sys.path.append(os.path.abspath("../"))
from fake_microsoft import GRAPH, FakeMicrosoft
from icon_azure_ad_admin.connection.connection import Connection
from icon_azure_ad_admin.connection.schema import Input
from icon_azure_ad_admin.util.token_cache import TokenCache

DEFAULT_TENANT = "6c1b2d9e-8a4f-4f0e-9d3b-5a7c1e2f3a4b"
SECOND_GUID = "11111111-2222-3333-4444-555555555555"
SUBSIDIARY = "subsidiary.com"
OTHER = "anothercompany.com"


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def connect(fake: FakeMicrosoft, allowed=None, tenant: str = DEFAULT_TENANT, clock=None) -> Connection:
    connection = Connection()
    connection.logger = logging.getLogger("connection logger")
    params = {
        Input.TENANT_ID: tenant,
        Input.APPLICATION_ID: "app_id",
        Input.APPLICATION_SECRET: {"secretKey": "app_secret"},
    }
    if allowed is not None:
        params[Input.ALLOWED_TENANTS] = allowed
    with patch("requests.post", side_effect=fake.post):
        if clock:
            # Use a controllable clock for the connection's token cache before it first authenticates
            with patch.object(TokenCache, "__init__", lambda self, clock_=clock: _init_cache(self, clock_)):
                connection.connect(params)
        else:
            connection.connect(params)
    return connection


def _init_cache(cache, clock):
    cache._clock = clock
    cache._guard = threading.Lock()
    cache._entries = {}
    cache._tenant_locks = {}


class TestDefaultTenantAuthentication(TestCase):
    def test_connect_authenticates_against_default_tenant_with_v1_flow(self):
        fake = FakeMicrosoft()
        connect(fake)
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
        fake = FakeMicrosoft()
        connection = connect(fake, allowed=None)
        self.assertEqual(connection.allowed_tenants, frozenset())
        self.assertEqual(connection.tenant, DEFAULT_TENANT)

    def test_get_auth_token_without_arguments_is_unchanged_public_api(self):
        fake = FakeMicrosoft()
        connection = connect(fake)
        with patch("requests.post", side_effect=fake.post):
            token = connection.get_auth_token()
        self.assertEqual(token, f"token-{DEFAULT_TENANT}-1")
        self.assertEqual(Connection.get_headers(token)["Authorization"], f"Bearer {token}")
        self.assertEqual(len(fake.token_requests), 1)  # served from cache

    def test_failed_default_authentication_raises_and_names_tenant(self):
        fake = FakeMicrosoft(consented=set())
        with self.assertRaises(PluginException) as ctx:
            connect(fake)
        self.assertIn(DEFAULT_TENANT, ctx.exception.cause)

    def test_connection_test_succeeds_and_reports_failure(self):
        fake = FakeMicrosoft()
        connection = connect(fake)
        self.assertEqual(connection.test(), {"success": True})
        connection._token_cache = TokenCache()
        fake.consented = set()
        with patch("requests.post", side_effect=fake.post):
            with self.assertRaises(ConnectionTestException):
                connection.test()


class TestTenantResolution(TestCase):
    def setUp(self):
        self.fake = FakeMicrosoft()
        self.connection = connect(self.fake, allowed=[SUBSIDIARY.upper(), SECOND_GUID, "  "])

    def test_no_override_uses_connection_tenant(self):
        for value in (None, "", "   "):
            self.assertEqual(self.connection.resolve_tenant(value), DEFAULT_TENANT)

    def test_override_equal_to_default_is_allowed_without_allowlist(self):
        connection = connect(self.fake, allowed=[])
        self.assertEqual(connection.resolve_tenant(DEFAULT_TENANT.upper()), DEFAULT_TENANT)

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
            connection = connect(self.fake, allowed=allowed)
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
        before = len(self.fake.token_requests)
        with self.assertRaises(PluginException) as ctx:
            self.connection.resolve_tenant(override)
        self.assertIn("Tenant Override", ctx.exception.cause)
        self.assertEqual(len(self.fake.token_requests), before)

    def test_invalid_allowed_tenant_entry_fails_connect(self):
        with self.assertRaises(PluginException) as ctx:
            connect(self.fake, allowed=[SUBSIDIARY, "https://evil.com"])
        self.assertIn("Allowed Tenants", ctx.exception.cause)

    def test_resolution_does_not_change_connection_state(self):
        self.connection.resolve_tenant(SUBSIDIARY)
        self.assertEqual(self.connection.tenant, DEFAULT_TENANT)


class TestTenantAuthentication(TestCase):
    def setUp(self):
        self.fake = FakeMicrosoft(consented={DEFAULT_TENANT, SUBSIDIARY, SECOND_GUID})
        self.connection = connect(self.fake, allowed=[SUBSIDIARY, SECOND_GUID, OTHER])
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
        before = len(self.fake.token_requests)
        with self.assertRaises(PluginException) as ctx:
            self.connection.get_auth_token(OTHER)
        self.assertIn(OTHER, ctx.exception.cause)
        self.assertIn("AADSTS700016", ctx.exception.data)
        new_requests = self.fake.token_requests[before:]
        self.assertEqual([r["tenant"] for r in new_requests], [OTHER])  # only the requested tenant was tried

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
        import requests

        with patch("requests.post", side_effect=requests.exceptions.ConnectTimeout("boom secret?")):
            with self.assertRaises(PluginException) as ctx:
                self.connection.get_auth_token(SUBSIDIARY)
        self.assertIn(SUBSIDIARY, ctx.exception.cause)
        self.assertNotIn("app_secret", str(ctx.exception.data))

    def test_malformed_token_response_is_a_plugin_exception(self):
        from fake_microsoft import FakeResponse

        with patch("requests.post", return_value=FakeResponse(200, {"no_token": True})):
            with self.assertRaises(PluginException) as ctx:
                self.connection.get_auth_token(SUBSIDIARY)
        self.assertIn(SUBSIDIARY, ctx.exception.cause)


class TestTokenCaching(TestCase):
    def test_tokens_are_cached_per_tenant_and_never_shared(self):
        fake = FakeMicrosoft()
        connection = connect(fake, allowed=[SUBSIDIARY, OTHER])
        with patch("requests.post", side_effect=fake.post):
            first = connection.get_auth_token(SUBSIDIARY)
            again = connection.get_auth_token("SUBSIDIARY.com")
            other = connection.get_auth_token(OTHER)
            default = connection.get_auth_token()
        self.assertEqual(first, again)
        self.assertEqual(len({first, other, default}), 3)
        self.assertEqual([r["tenant"] for r in fake.token_requests], [DEFAULT_TENANT, SUBSIDIARY, OTHER])

    def test_token_expires_using_microsoft_lifetime_minus_safety_margin(self):
        clock = FakeClock()
        fake = FakeMicrosoft(expires_in="3600")
        connection = connect(fake, allowed=[SUBSIDIARY], clock=clock)
        with patch("requests.post", side_effect=fake.post):
            connection.get_auth_token(SUBSIDIARY)
            clock.now += 3600 - 300 - 1  # still inside the safety margin
            connection.get_auth_token(SUBSIDIARY)
            self.assertEqual(len(fake.token_requests), 2)  # default (connect) + subsidiary
            clock.now += 2  # now within 300s of expiry
            connection.get_auth_token(SUBSIDIARY)
        self.assertEqual(len(fake.token_requests), 3)

    def test_short_lifetime_from_microsoft_is_respected(self):
        clock = FakeClock()
        fake = FakeMicrosoft(expires_in="900")
        connection = connect(fake, allowed=[SUBSIDIARY], clock=clock)
        with patch("requests.post", side_effect=fake.post):
            connection.get_auth_token(SUBSIDIARY)
            clock.now += 599
            connection.get_auth_token(SUBSIDIARY)
            self.assertEqual(len(fake.token_requests), 2)
            clock.now += 2
            connection.get_auth_token(SUBSIDIARY)
        self.assertEqual(len(fake.token_requests), 3)

    @parameterized.expand([("missing", None), ("garbage", "soon"), ("none_value", "")])
    def test_missing_or_invalid_lifetime_falls_back_to_one_hour_minus_margin(self, _name, expires_in):
        clock = FakeClock()
        fake = FakeMicrosoft(expires_in=expires_in)
        connection = connect(fake, clock=clock)
        with patch("requests.post", side_effect=fake.post):
            clock.now += 3299
            connection.get_auth_token()
            self.assertEqual(len(fake.token_requests), 1)
            clock.now += 2
            connection.get_auth_token()
        self.assertEqual(len(fake.token_requests), 2)

    def test_lifetime_shorter_than_margin_is_never_cached(self):
        fake = FakeMicrosoft(expires_in="120")
        connection = connect(fake, allowed=[SUBSIDIARY])
        with patch("requests.post", side_effect=fake.post):
            connection.get_auth_token(SUBSIDIARY)
            connection.get_auth_token(SUBSIDIARY)
        self.assertEqual([r["tenant"] for r in fake.token_requests].count(SUBSIDIARY), 2)

    def test_reconnect_discards_tokens(self):
        fake = FakeMicrosoft()
        connection = connect(fake, allowed=[SUBSIDIARY])
        with patch("requests.post", side_effect=fake.post):
            connection.get_auth_token(SUBSIDIARY)
            connection.connect(
                {
                    Input.TENANT_ID: DEFAULT_TENANT,
                    Input.APPLICATION_ID: "app_id",
                    Input.APPLICATION_SECRET: {"secretKey": "app_secret"},
                }
            )
            with self.assertRaises(PluginException):
                connection.get_auth_token(SUBSIDIARY)  # no longer allowed after reconnect without the allowlist


class TestGraphRequest(TestCase):
    def setUp(self):
        self.fake = FakeMicrosoft()
        self.connection = connect(self.fake, allowed=[SUBSIDIARY])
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
        self.assertEqual(first["token"], f"token-{DEFAULT_TENANT}-1")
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
        self.assertEqual(self.fake.graph_requests[-1]["token"], f"token-{DEFAULT_TENANT}-1")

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
        self.assertEqual(
            [r["tenant"] for r in self.fake.token_requests if r["tenant"] != DEFAULT_TENANT], [SUBSIDIARY, SUBSIDIARY]
        )

    def test_401_refresh_does_not_touch_other_tenants_tokens(self):
        default_token = self.connection.get_auth_token()
        sub_token = self.connection.get_auth_token(SUBSIDIARY)
        self.fake.force_401_for.add(sub_token)
        self.connection.graph_request("GET", "/users/a", tenant_override=SUBSIDIARY)
        self.assertEqual(self.connection.get_auth_token(), default_token)

    def test_persistent_401_raises_naming_tenant_and_retries_only_once(self):
        with patch("requests.request", return_value=self.fake_401()) as mocked:
            with self.assertRaises(PluginException) as ctx:
                self.connection.graph_request("POST", "/users/a/revokeSignInSessions", tenant_override=SUBSIDIARY)
        self.assertEqual(mocked.call_count, 2)
        self.assertIn(SUBSIDIARY, ctx.exception.cause)

    def test_non_401_errors_are_returned_without_retry(self):
        from fake_microsoft import FakeResponse

        with patch("requests.request", return_value=FakeResponse(403, {"error": "forbidden"})) as mocked:
            response = self.connection.graph_request("PATCH", "/users/a", json={})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(mocked.call_count, 1)

    @staticmethod
    def fake_401():
        from fake_microsoft import FakeResponse

        return FakeResponse(401, {"error": "invalid"})


class TestConcurrency(TestCase):
    def test_parallel_actions_for_different_tenants_use_their_own_tokens(self):
        tenants = [SUBSIDIARY, OTHER, SECOND_GUID, None]
        fake = FakeMicrosoft()
        connection = connect(fake, allowed=[SUBSIDIARY, OTHER, SECOND_GUID])
        errors, results = [], []
        barrier = threading.Barrier(len(tenants) * 5)

        def worker(tenant):
            try:
                barrier.wait(timeout=10)
                for _ in range(10):
                    connection.graph_request("GET", "/users/a", tenant_override=tenant)
                results.append(tenant)
            except Exception as error:  # pylint: disable=broad-except
                errors.append(error)

        with patch("requests.post", side_effect=fake.post), patch("requests.request", side_effect=fake.request):
            threads = [threading.Thread(target=worker, args=(tenant,)) for tenant in tenants for _ in range(5)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), len(threads))
        for call in fake.graph_requests:
            self.assertIn("-", call["token"])
        by_tenant = {}
        for call in fake.graph_requests:
            tenant_of_token = call["token"][len("token-") : call["token"].rindex("-")]
            by_tenant.setdefault(tenant_of_token, 0)
            by_tenant[tenant_of_token] += 1
        self.assertEqual(by_tenant, {SUBSIDIARY: 50, OTHER: 50, SECOND_GUID: 50, DEFAULT_TENANT: 50})
        # Each tenant authenticated exactly once despite 5 concurrent callers (default also authenticated in connect)
        requested = [r["tenant"] for r in fake.token_requests]
        for tenant in (SUBSIDIARY, OTHER, SECOND_GUID, DEFAULT_TENANT):
            self.assertEqual(requested.count(tenant), 1, tenant)
        self.assertEqual(connection.tenant, DEFAULT_TENANT)

    def test_one_slow_tenant_does_not_block_another(self):
        fake = FakeMicrosoft()
        connection = connect(fake, allowed=[SUBSIDIARY, OTHER])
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
            other = connection.get_auth_token(OTHER)  # must complete while subsidiary is still waiting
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
            connection = connect(fake, allowed=[SUBSIDIARY, OTHER])
            with patch("requests.post", side_effect=fake.post), patch("requests.request", side_effect=fake.request):
                token = connection.get_auth_token(SUBSIDIARY)
                self.fake_forced_401(fake, token)
                connection.graph_request("GET", "/users/a", tenant_override=SUBSIDIARY)
                with self.assertRaises(PluginException) as ctx:
                    connection.get_auth_token(OTHER)
        output = (
            "\n".join(logs.output) + str(ctx.exception.cause) + str(ctx.exception.assistance) + str(ctx.exception.data)
        )
        self.assertNotIn("app_secret", output)
        for issued in fake.valid_tokens | {token}:
            self.assertNotIn(issued, output)

    @staticmethod
    def fake_forced_401(fake, token):
        fake.force_401_for.add(token)
