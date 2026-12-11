import insightconnect_plugin_runtime

# Custom imports below
import time
from typing import Any
from urllib.parse import quote

import requests
from insightconnect_plugin_runtime.exceptions import ConnectionTestException, PluginException

from icon_azure_ad_admin.util.constants import (
    DEFAULT_REQUESTS_TIMEOUT,
    DEFAULT_TOKEN_LIFETIME,
    GRAPH_BASE_URL,
    TOKEN_EXPIRY_SAFETY_MARGIN,
)

from .schema import ConnectionSchema, Input


class Connection(insightconnect_plugin_runtime.Connection):
    def __init__(self):
        super(self.__class__, self).__init__(input=ConnectionSchema())
        self.O365_AUTH_ENDPOINT = "https://login.microsoftonline.com/{}/oauth2/token"
        self.SCOPE = "https://graph.microsoft.com"
        self.tenant = ""  # Default tenant, from the connection
        self.app_secret = ""  # nosec
        self.app_id = ""
        self.allowed_tenants: frozenset[str] = frozenset()
        # Token and expiry (monotonic clock) for each tenant, so a step reuses its login whichever tenant it targets
        self._tokens: dict[str, tuple[str, float]] = {}

    def connect(self, params: dict[str, Any]) -> None:
        self.logger.info("Connect: Connecting...")
        self.tenant = params.get(Input.TENANT_ID)
        self.app_id = params.get(Input.APPLICATION_ID)
        self.app_secret = params.get(Input.APPLICATION_SECRET).get("secretKey")
        self.allowed_tenants = frozenset(
            tenant.strip().lower() for tenant in params.get(Input.ALLOWED_TENANTS, []) if tenant.strip()
        )
        self._tokens = {}

    def resolve_tenant(self, tenant_override: str = "") -> str:
        """
        Return the tenant an action must authenticate against.

        An empty override, or one equal to the connection's tenant, selects the connection's tenant. Any other
        override must be listed in Allowed Tenants. This never falls back to the connection's tenant.
        """
        tenant = (tenant_override or "").strip().lower()
        if not tenant or tenant == self.tenant.strip().lower():
            return self.tenant
        if tenant not in self.allowed_tenants:
            raise PluginException(
                cause=f"Tenant '{tenant_override.strip()[:100]}' is not permitted.",
                assistance="Add the tenant to the connection's Allowed Tenants, or leave Tenant Override empty to use "
                "the connection's Tenant ID.",
            )
        return tenant

    def get_auth_token(self, tenant_override: str = "") -> str:
        """Return an access token for the resolved tenant, requesting a new one once it is within the safety margin of expiring."""
        tenant = self.resolve_tenant(tenant_override)
        if (cached := self._tokens.get(tenant)) and time.monotonic() < cached[1]:
            return cached[0]
        token, lifetime = self._request_token(tenant)
        self._tokens[tenant] = (token, time.monotonic() + max(lifetime - TOKEN_EXPIRY_SAFETY_MARGIN, 0))
        return token

    def _request_token(self, tenant: str) -> tuple[str, int]:
        self.logger.info(f"Requesting access token for tenant: {tenant}")
        data = {
            "grant_type": "client_credentials",
            "client_id": self.app_id,
            "resource": self.SCOPE,
            "client_secret": self.app_secret,
        }
        endpoint = self.O365_AUTH_ENDPOINT.format(quote(tenant, safe=""))
        try:
            response = requests.post(endpoint, data=data, timeout=DEFAULT_REQUESTS_TIMEOUT)
        except requests.exceptions.RequestException as error:
            raise PluginException(
                cause=f"Unable to reach the Microsoft authentication service for tenant '{tenant}'.",
                assistance="Check network connectivity and try again.",
                data=error,
            ) from error
        self.logger.info(f"Authentication request for tenant '{tenant}' returned status {response.status_code}")
        if response.status_code != 200:
            raise PluginException(
                cause=f"Unable to authorize against Microsoft Graph API for tenant '{tenant}'.",
                assistance="Verify the tenant ID or domain is correct, the application secret is valid, and an "
                "administrator of that tenant has granted the application admin consent. The request was not "
                "retried against any other tenant.",
                data=response.text,
            )
        try:
            body = response.json()
            token = body["access_token"]
            lifetime = int(body.get("expires_in", DEFAULT_TOKEN_LIFETIME))
        except (ValueError, KeyError, TypeError) as error:
            raise PluginException(
                cause=f"Microsoft returned an unexpected authentication response for tenant '{tenant}'.",
                assistance="Please try again. If the problem persists, contact support.",
                # The body of a token endpoint is left out on purpose
                data=f"Status {response.status_code}, content type {response.headers.get('Content-Type')}",
            ) from error
        return token, lifetime

    @staticmethod
    def get_headers(auth_token):
        headers = {"Content-type": "application/json", "Authorization": "Bearer " + auth_token}
        return headers

    @staticmethod
    def _build_graph_url(path: str) -> str:
        """Build a Graph URL. Absolute URLs (such as @odata.nextLink values) must point at Microsoft Graph."""
        if "://" in path:
            if not path.startswith(GRAPH_BASE_URL + "/"):
                raise PluginException(
                    cause="The URL is not a Microsoft Graph URL.",
                    assistance="Only Microsoft Graph URLs can be requested.",
                )
            return path
        return GRAPH_BASE_URL + (path if path.startswith("/") else "/" + path)

    def graph_request(
        self,
        method: str,
        path: str,
        tenant_override: str = "",
        headers: dict[str, str] | None = None,
        **kwargs: Any,
    ) -> requests.Response:
        """
        Send a Microsoft Graph request authenticated for the resolved tenant.

        The tenant is resolved and its token is reused until it expires. The response is returned for the
        caller to interpret.

        :param method: HTTP method
        :param path: Graph path such as ``/users/{id}`` or an absolute https://graph.microsoft.com URL
        :param tenant_override: Tenant ID or domain, or empty to use the connection's tenant
        :param headers: Additional headers, merged with the Authorization header
        :param kwargs: Passed to ``requests.request`` (json, data, params)
        """
        url = self._build_graph_url(path)
        request_headers = {**self.get_headers(self.get_auth_token(tenant_override)), **(headers or {})}
        return requests.request(
            method=method, url=url, headers=request_headers, timeout=DEFAULT_REQUESTS_TIMEOUT, **kwargs
        )

    def test(self) -> dict[str, bool]:
        try:
            self.get_auth_token()
        except PluginException as error:
            raise ConnectionTestException(
                cause="Unable to authorize against Microsoft graph API.",
                assistance="The application may not be authorized to connect "
                "to the Microsoft Graph API. Please contact your "
                "Azure administrator.",
                data=error.data,
            )
        return {"success": True}
