import requests
from insightconnect_plugin_runtime.exceptions import PluginException

API_URL = "https://api.ip2location.io/"
TIMEOUT = 30
USER_AGENT = "rapid7-insightconnect-ip2location_io/1.0.0"

# Assistance picked by HTTP status, following the IP2Location.io error code table.
ASSISTANCE_BY_STATUS = {
    400: "Check that the input is a valid IPv4 or IPv6 address.",
    401: "Check the API key in your IP2Location.io dashboard, or leave it empty to look up keyless.",
    402: "The IP2Location.io account does not have enough credits. Check the credit balance in your IP2Location.io dashboard.",
    403: "The IP address this plugin runs from has been blocked from accessing the IP2Location.io service.",
    429: "The keyless daily limit or the monthly limit of a Free plan key is used up. "
    "Try again after it resets, or use an API key with a higher limit.",
    500: "The IP2Location.io API reported an internal server error. Try again later.",
}
DEFAULT_ASSISTANCE = "Check the error returned by the IP2Location.io API and try again."


class IP2LocationIOAPI:
    def __init__(self, api_key: str, logger):
        self.api_key = (api_key or "").strip()
        self.logger = logger

    def lookup(self, address: str) -> dict:
        address = "" if address is None else str(address).strip()
        if not address:
            raise PluginException(
                cause="IP address is empty.",
                assistance=ASSISTANCE_BY_STATUS[400],
            )
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if self.api_key:
            # The key goes in the Authorization header rather than the URL, so it stays out of logs.
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            self.logger.info("No API key is set, so the lookup is keyless (1,000 lookups a day).")

        try:
            response = requests.get(API_URL, params={"ip": address}, headers=headers, timeout=TIMEOUT)
        except requests.exceptions.Timeout as error:
            raise PluginException(preset=PluginException.Preset.TIMEOUT, data=error)
        except requests.exceptions.RequestException as error:
            raise PluginException(preset=PluginException.Preset.CONNECTION_ERROR, data=error)

        body = self._parse_json(response)
        error_message = self._error_message(body)
        status = response.status_code

        if status in (401, 429) or error_message:
            default_cause = {401: "Invalid API key.", 429: "The lookup limit was reached."}.get(status)
            raise PluginException(
                cause=error_message or default_cause or f"The IP2Location.io API returned HTTP {status}.",
                assistance=ASSISTANCE_BY_STATUS.get(status, DEFAULT_ASSISTANCE),
                data=self._error_data(response),
            )
        if status >= 400 or not isinstance(body, dict):
            raise PluginException(preset=PluginException.Preset.UNKNOWN, data=self._error_data(response))
        return body

    @staticmethod
    def _parse_json(response):
        try:
            return response.json()
        except ValueError:
            preset = (
                PluginException.Preset.SERVER_ERROR
                if response.status_code >= 500
                else PluginException.Preset.INVALID_JSON
            )
            raise PluginException(preset=preset, data=IP2LocationIOAPI._error_data(response))

    @staticmethod
    def _error_data(response) -> str:
        # Keep the HTTP status next to the body, so a 403 or 502 from a proxy can be told apart.
        return f"HTTP {response.status_code}: {response.text}"

    @staticmethod
    def _error_message(body) -> str:
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            return body["error"].get("error_message") or ""
        return ""
