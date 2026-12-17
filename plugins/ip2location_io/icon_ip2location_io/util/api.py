import requests
from insightconnect_plugin_runtime.exceptions import PluginException

API_URL = "https://api.ip2location.io/"
TIMEOUT = 30
USER_AGENT = "rapid7-insightconnect-ip2location_io/1.0.0"


class IP2LocationIOAPI:
    def __init__(self, api_key: str, logger):
        self.api_key = (api_key or "").strip()
        self.logger = logger

    def lookup(self, address: str) -> dict:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self.api_key:
            # The key goes in the Authorization header rather than the URL, so it stays out of logs.
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            self.logger.info("No API key is set, so the lookup is keyless (1,000 lookups a day).")

        try:
            response = requests.get(API_URL, params={"ip": str(address).strip()}, headers=headers, timeout=TIMEOUT)
        except requests.exceptions.Timeout as error:
            raise PluginException(preset=PluginException.Preset.TIMEOUT, data=error)
        except requests.exceptions.RequestException as error:
            raise PluginException(preset=PluginException.Preset.CONNECTION_ERROR, data=error)

        body = self._parse_json(response)
        error_message = self._error_message(body)

        if response.status_code == 401:
            raise PluginException(
                cause=error_message or "Invalid API key.",
                assistance="Check the API key in your IP2Location.io dashboard, or leave it empty to look up keyless.",
                data=response.text,
            )
        if response.status_code == 429:
            raise PluginException(
                cause=error_message or "The lookup limit was reached.",
                assistance="The keyless daily limit or the monthly limit of a Free plan key is used up. "
                "Try again after it resets, or use an API key with a higher limit.",
                data=response.text,
            )
        if error_message:
            raise PluginException(
                cause=error_message,
                assistance="Check that the input is a valid IPv4 or IPv6 address.",
                data=response.text,
            )
        if response.status_code >= 400 or not isinstance(body, dict):
            raise PluginException(preset=PluginException.Preset.UNKNOWN, data=response.text)
        return body

    @staticmethod
    def _parse_json(response):
        try:
            return response.json()
        except ValueError:
            if response.status_code >= 500:
                raise PluginException(preset=PluginException.Preset.SERVER_ERROR, data=response.text)
            raise PluginException(preset=PluginException.Preset.INVALID_JSON, data=response.text)

    @staticmethod
    def _error_message(body) -> str:
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            return body["error"].get("error_message") or ""
        return ""
