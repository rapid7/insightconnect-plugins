import json
import re
import threading
from typing import Dict, List, Optional, Set
from urllib.parse import unquote

import requests

GRAPH = "https://graph.microsoft.com/v1.0"
LOGIN_PREFIX = "https://login.microsoftonline.com/"
LOGIN_SUFFIX = "/oauth2/token"


class FakeResponse:
    def __init__(self, status_code: int, body=None) -> None:
        self.status_code = status_code
        self._body = body
        self.text = json.dumps(body) if body is not None else ""

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(f"{self.status_code} Error")

    def json(self):
        if self._body is None:
            raise ValueError("No JSON body")
        return self._body


class FakeMicrosoft:
    """
    Stand-in for the Microsoft login endpoint and Microsoft Graph, usable as ``side_effect`` for
    ``requests.post`` (token) and ``requests.request`` (Graph).

    Tokens are bound to the tenant they were issued for ("token-<tenant>-<n>"). Tenants without admin consent
    get an AADSTS700016 error from the token endpoint.
    """

    def __init__(self, consented: Optional[Set[str]] = None, expires_in: Optional[object] = "3599") -> None:
        self.consented = consented
        self.expires_in = expires_in
        self._lock = threading.Lock()
        self._issued = 0
        self.valid_tokens: Set[str] = set()
        self.token_requests: List[dict] = []
        self.graph_requests: List[dict] = []
        self.force_401_for: Set[str] = set()  # tokens Graph should reject once

    # --- login endpoint
    def post(self, url, data=None, timeout=None, **kwargs):
        tenant = unquote(url[len(LOGIN_PREFIX) : -len(LOGIN_SUFFIX)])
        with self._lock:
            self.token_requests.append({"url": url, "tenant": tenant, "data": dict(data or {}), "timeout": timeout})
            if self.consented is not None and tenant.lower() not in self.consented:
                return FakeResponse(
                    400,
                    {
                        "error": "unauthorized_client",
                        "error_description": f"AADSTS700016: Application not found in {tenant}",
                    },
                )
            if (data or {}).get("client_secret") != "app_secret":
                return FakeResponse(401, {"error": "invalid_client"})
            self._issued += 1
            token = f"token-{tenant.lower()}-{self._issued}"
            self.valid_tokens.add(token)
            body = {"access_token": token}
            if self.expires_in is not None:
                body["expires_in"] = self.expires_in
            return FakeResponse(200, body)

    # --- Graph
    def request(self, method=None, url=None, headers=None, timeout=None, **kwargs):
        auth = (headers or {}).get("Authorization", "")
        token = auth[len("Bearer ") :] if auth.startswith("Bearer ") else ""
        with self._lock:
            self.graph_requests.append(
                {
                    "method": method,
                    "url": url,
                    "token": token,
                    "headers": dict(headers or {}),
                    "timeout": timeout,
                    **kwargs,
                }
            )
            if token in self.force_401_for:
                self.force_401_for.discard(token)
                self.valid_tokens.discard(token)
                return FakeResponse(401, {"error": {"code": "InvalidAuthenticationToken"}})
            if token not in self.valid_tokens:
                return FakeResponse(401, {"error": {"code": "InvalidAuthenticationToken"}})
        return self._route(method, url, kwargs)

    @staticmethod
    def _route(method: str, url: str, kwargs: Dict):
        if not url.startswith(GRAPH):
            return FakeResponse(404)
        path = url[len(GRAPH) :]
        # Tolerate the tenant segment older plugin versions put in @odata.nextLink values
        path = re.sub(r"^/[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}(?=/)", "", path, flags=re.IGNORECASE)
        if path.startswith("/users/") and path.endswith("/sendMail"):
            return FakeResponse(202)
        if path.startswith("/users/") and path.endswith("/revokeSignInSessions"):
            return FakeResponse(200, {"value": True})
        if path.startswith("/users/") and "/memberOf" in path:
            return FakeResponse(200, {"value": [{"id": "g1"}]})
        if path.startswith("/users/"):
            if method == "GET":
                return FakeResponse(200, {"id": "user-object-id", "accountEnabled": True, "userPrincipalName": "u"})
            return FakeResponse(204)
        if path == "/users":
            return FakeResponse(201)
        if path.startswith("/groups/") and path.endswith("/members/$ref"):
            return FakeResponse(204)
        if path.startswith("/groups/") and "/members/" in path:
            return FakeResponse(204)
        if path.startswith("/groups/") and path.endswith("/members?$count=true"):
            return FakeResponse(200, {"value": [{"id": "m1"}], "@odata.count": 1})
        if path.startswith("/groups"):
            return FakeResponse(200, {"value": [{"id": "group-1", "displayName": "g"}]})
        if path == "/devices":
            return FakeResponse(200, {"value": [{"id": "d1"}]})
        if path.startswith("/devices/"):
            if method == "GET":
                return FakeResponse(200, {"id": "device-1", "displayName": "d"})
            return FakeResponse(204)
        return FakeResponse(404)
