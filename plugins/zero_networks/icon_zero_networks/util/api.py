import logging
from typing import Any, Dict, Optional
from urllib.parse import quote

from insightconnect_plugin_runtime.exceptions import (
    APIException,
    HTTPStatusCodes,
    PluginException,
)
from insightconnect_plugin_runtime.helper import make_request
from requests import Request, Response


class ZeroNetworksAPI:
    """
    Thin client for the Zero Networks API.

    Authentication is a plain API key sent in the ``Authorization`` header, as described by
    the ``api_key`` security scheme in the Zero Networks OpenAPI document.
    """

    DEFAULT_TIMEOUT = 60
    # Every error status is let through make_request so that _raise_for_status always has the response
    # at hand: the runtime only keeps it as exception data for the statuses it has a preset for.
    ERROR_STATUS_CODES = list(range(400, 600))

    def __init__(self, url: str, api_key: str, logger: logging.Logger) -> None:
        self.url = url.rstrip("/")
        self.api_key = api_key
        self.logger = logger

    def test_connection(self) -> None:
        """Make the cheapest authenticated call available to confirm the URL and API key work."""
        self._call("GET", "/assets", params={"_limit": 1})

    def search_asset_id(self, fqdn: str) -> Optional[str]:
        """
        Look up an asset ID by fully qualified domain name.

        Zero Networks answers with ``200`` and an object that has no ``assetId`` when nothing matches,
        so that is the only answer treated as "not found". Any error status, ``404`` included, is raised:
        a ``404`` here more likely means a wrong URL in the connection than a missing asset.
        """
        response = self._call("GET", "/assets/searchId", params={"fqdn": fqdn})
        return response.get("assetId") or None

    def set_asset_quarantine(self, asset_id: str, quarantine: bool) -> None:
        """Enable or disable quarantine for an asset. The API replies with an empty object."""
        # Quote the ID so that a "/" or "?" in it cannot change which URL the request goes to.
        self._call(
            "PUT", f"/assets/{quote(asset_id, safe=':')}/actions/quarantine", json_data={"quarantine": quarantine}
        )

    def _call(
        self, method: str, endpoint: str, params: Dict[str, Any] = None, json_data: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        url = f"{self.url}{endpoint}"
        request = Request(
            method=method,
            url=url,
            headers={"Authorization": self.api_key, "Accept": "application/json"},
            params=params,
            json=json_data,
        )

        response = make_request(
            _request=request,
            timeout=self.DEFAULT_TIMEOUT,
            allowed_status_codes=self.ERROR_STATUS_CODES,
        )
        self._raise_for_status(response, url)

        return self._to_json(response)

    @staticmethod
    def _raise_for_status(response: Response, url: str) -> None:
        """Raise an APIException that carries the status code and body of any error response."""
        status_code = response.status_code
        if status_code < 400:
            return

        if status_code == HTTPStatusCodes.UNAUTHORIZED:
            cause = "The Zero Networks API rejected the provided API key."
            assistance = "Verify the API key in the connection configuration and try again."
        elif status_code == HTTPStatusCodes.FORBIDDEN:
            cause = "The provided API key is not permitted to perform this operation."
            assistance = "Verify that the API key has the required permissions in the Zero Networks portal."
        elif status_code == HTTPStatusCodes.NOT_FOUND:
            cause = f"The Zero Networks API returned no resource at {url}."
            assistance = "Verify the URL connection setting and the supplied identifiers, then try again."
        elif status_code >= 500:
            cause = f"The Zero Networks API returned a server error (HTTP {status_code})."
            assistance = "Try again later. If the issue persists, check the status of the Zero Networks service."
        else:
            cause = f"The Zero Networks API rejected the request (HTTP {status_code})."
            assistance = "Check the response details and the supplied inputs, then try again."

        raise APIException(cause=cause, assistance=assistance, data=response.text, status_code=status_code)

    @staticmethod
    def _to_json(response: Response) -> Dict[str, Any]:
        """Return the decoded body, tolerating the empty bodies the action endpoints reply with."""
        if not response.content:
            return {}

        try:
            body = response.json()
        except ValueError as error:
            raise PluginException(
                preset=PluginException.Preset.INVALID_JSON,
                data=response.text,
            ) from error

        if not isinstance(body, dict):
            raise PluginException(
                cause="The Zero Networks API returned an unexpected response.",
                assistance="Expected a JSON object. Verify the URL connection setting and try again.",
                data=response.text,
            )

        return body
