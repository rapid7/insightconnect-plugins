import insightconnect_plugin_runtime

# Custom imports below
import time
from typing import Any
from urllib.parse import quote, urlparse

import requests
from insightconnect_plugin_runtime.exceptions import ConnectionTestException, PluginException

from icon_azure_ad_admin.util.constants import (
    DEFAULT_REQUESTS_TIMEOUT,
    DEFAULT_TOKEN_LIFETIME,
    GRAPH_BASE_URL,
    GRAPH_HOST,
    TOKEN_EXPIRY_SAFETY_MARGIN,
)
from icon_azure_ad_admin.util.identity import normalize_tenant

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
        # The one cached token, as (tenant key, token, expiry on the monotonic clock). It is only reused for
        # the tenant it was issued for, and is replaced as a whole, so no lock is needed.
        self._token: tuple[str, str, float] | None = None

    def connect(self, params):
        self.logger.info("Connect: Connecting...")
        self.tenant = params.get(Input.TENANT_ID)
        self.app_id = params.get(Input.APPLICATION_ID)
        self.app_secret = params.get(Input.APPLICATION_SECRET).get("secretKey")
        self.allowed_tenants = self._parse_allowed_tenants(params.get(Input.ALLOWED_TENANTS))
        self._token = None  # The token is requested on first use, once the tenant to target is known

    @staticmethod
    def _parse_allowed_tenants(allowed_tenants: list[str] | None) -> frozenset[str]:
        allowed = set()
        for entry in allowed_tenants or []:
            if isinstance(entry, str) and not entry.strip():
                continue  # Ignore blank rows
            try:
                allowed.add(normalize_tenant(entry))
            except PluginException as error:
                raise PluginException(
                    cause="An entry in Allowed Tenants is not a valid tenant ID or domain.",
                    assistance="Each entry must be a tenant ID (GUID) or a domain name such as contoso.onmicrosoft.com.",
                    data=f"Invalid entry: {str(entry)[:100]!r}",
                ) from error
        return frozenset(allowed)

    def resolve_tenant(self, tenant_override: str | None = None) -> str:
        """
        Return the tenant an action must authenticate against and send its requests to.

        No override (or a blank one) selects the connection's tenant. An override equal to the connection's
        tenant is accepted. Any other override must be a valid tenant ID or domain that is listed in the
        connection's Allowed Tenants; otherwise it is rejected. This never falls back to the default tenant.
        """
        if tenant_override is None or (isinstance(tenant_override, str) and not tenant_override.strip()):
            return self.tenant
        try:
            requested = normalize_tenant(tenant_override)
        except PluginException as error:
            raise PluginException(
                cause="Tenant Override is not a valid tenant ID or domain.",
                assistance="Provide a tenant ID (GUID) or a verified domain name such as contoso.onmicrosoft.com.",
                data=f"Invalid value: {str(tenant_override)[:100]!r}",
            ) from error
        if requested == str(self.tenant).strip().lower():
            return self.tenant
        if requested not in self.allowed_tenants:
            raise PluginException(
                cause=f"Tenant '{requested}' is not permitted.",
                assistance="Add the tenant to the connection's Allowed Tenants, or leave Tenant Override empty to use "
                "the connection's Tenant ID.",
            )
        return requested

    def get_auth_token(self, tenant_override: str | None = None) -> str:
        """Return a valid access token for the resolved tenant, requesting a new one only when needed."""
        return self._get_token_for_tenant(self.resolve_tenant(tenant_override))

    def _get_token_for_tenant(self, tenant: str) -> str:
        key = str(tenant).lower()
        cached = self._token  # Read once so a concurrent replacement cannot change what we check
        if cached and cached[0] == key and time.monotonic() < cached[2]:
            return cached[1]
        token, lifetime = self._request_token(tenant)
        self._token = (key, token, time.monotonic() + max(lifetime - TOKEN_EXPIRY_SAFETY_MARGIN, 0))
        return token

    def _request_token(self, tenant: str) -> tuple[str, int]:
        self.logger.info(f"Requesting access token for tenant: {tenant}")
        data = {
            "grant_type": "client_credentials",
            "client_id": self.app_id,
            "resource": self.SCOPE,
            "client_secret": self.app_secret,
        }
        endpoint = self.O365_AUTH_ENDPOINT.format(quote(str(tenant), safe=""))
        try:
            response = requests.post(endpoint, data=data, timeout=DEFAULT_REQUESTS_TIMEOUT)
        except requests.exceptions.RequestException as error:
            raise PluginException(
                cause=f"Unable to reach the Microsoft authentication service for tenant '{tenant}'.",
                assistance="Check network connectivity and try again.",
                data=type(error).__name__,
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
        except (ValueError, KeyError, TypeError) as error:
            raise PluginException(
                cause=f"Microsoft returned an unexpected authentication response for tenant '{tenant}'.",
                assistance="Please try again. If the problem persists, contact support.",
            ) from error
        try:
            lifetime = int(body.get("expires_in", DEFAULT_TOKEN_LIFETIME))
        except (ValueError, TypeError):
            lifetime = DEFAULT_TOKEN_LIFETIME
        return token, lifetime

    @staticmethod
    def get_headers(auth_token):
        headers = {"Content-type": "application/json", "Authorization": "Bearer " + auth_token}
        return headers

    @staticmethod
    def _build_graph_url(path: str) -> str:
        """Build a Graph URL. Absolute URLs (such as @odata.nextLink values) must point at Microsoft Graph."""
        if "://" in path:
            parsed = urlparse(path)
            if parsed.scheme != "https" or parsed.netloc.lower() != GRAPH_HOST:
                raise PluginException(
                    cause="The URL is not a Microsoft Graph URL.",
                    assistance=f"Only https://{GRAPH_HOST} URLs can be requested.",
                )
            return path
        return GRAPH_BASE_URL + (path if path.startswith("/") else "/" + path)

    def graph_request(
        self,
        method: str,
        path: str,
        tenant_override: str | None = None,
        headers: dict[str, str] | None = None,
        timeout: float | None = DEFAULT_REQUESTS_TIMEOUT,
        **kwargs: Any,
    ) -> requests.Response:
        """
        Send a Microsoft Graph request authenticated for the resolved tenant.

        The tenant is resolved once per call, before any token is requested, and no shared "current tenant" state
        is read or written. If Graph answers 401, the cached token is discarded and the request is retried exactly once with
        a fresh token for the same tenant. Other status codes are returned for the caller to interpret.

        :param method: HTTP method
        :param path: Graph path such as ``/users/{id}`` or an absolute https://graph.microsoft.com URL
        :param tenant_override: Tenant ID or domain, or None to use the connection's tenant
        :param headers: Additional headers (the Authorization header is always set by this method)
        :param kwargs: Passed to ``requests.request`` (json, data, params)
        """
        tenant = self.resolve_tenant(tenant_override)
        url = self._build_graph_url(path)
        token = self._get_token_for_tenant(tenant)
        response = self._send(method, url, token, headers, timeout, kwargs)
        if response.status_code == 401:
            self.logger.info(f"Microsoft Graph returned 401 for tenant '{tenant}'. Refreshing the token once.")
            if self._token and self._token[1] == token:
                self._token = None
            token = self._get_token_for_tenant(tenant)
            response = self._send(method, url, token, headers, timeout, kwargs)
            if response.status_code == 401:
                raise PluginException(
                    cause=f"Microsoft Graph rejected the access token for tenant '{tenant}'.",
                    assistance="Verify the application has been granted admin consent in that tenant.",
                    data=response.text,
                )
        return response

    def _send(self, method, url, token, headers, timeout, kwargs) -> requests.Response:
        request_headers = self.get_headers(token)
        if headers:
            request_headers.update({key: value for key, value in headers.items() if key.lower() != "authorization"})
        return requests.request(method=method, url=url, headers=request_headers, timeout=timeout, **kwargs)

    def test(self):
        try:
            self.get_auth_token()
        except PluginException as error:
            raise ConnectionTestException(
                cause="Unable to authorize against Microsoft graph API.",
                assistance="The application may not be authorized to connect "
                "to the Microsoft Graph API. Please contact your "
                "Azure administrator.",
                data=error.cause,
            ) from error
        return {"success": True}
