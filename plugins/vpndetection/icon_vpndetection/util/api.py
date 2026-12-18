import ipaddress

import requests
from insightconnect_plugin_runtime.exceptions import PluginException

API_URL = "https://api.vpndetection.io/"
TIMEOUT = 10
USER_AGENT = "rapid7-insightconnect-vpndetection/1.0.1"

DETECTIONS = ("vpn", "relay", "tor", "hosting", "cdn", "resproxy", "dcproxy", "ispproxy", "mobproxy", "pubproxy")
# An answer leaves out the flags the API key doesn't cover, which must not read as a clean address.
COVERED_FLAGS = (
    "is_vpn",
    "is_hosting",
    "is_cdn",
    "is_resproxy",
    "is_dcproxy",
    "is_ispproxy",
    "is_mobproxy",
    "is_pubproxy",
    "is_carrier",
    "is_satellite",
    "is_ssh",
    "is_smtp",
    "is_web",
    "is_dns_resolver",
    "is_bittorrent",
)
CORE_FLAGS = ("is_bogon", "is_relay", "is_tor", "is_anycast")
DETECTION_FIELDS = ("provider", "provider_name", "confidence", "last_seen")
LOCATION_FIELDS = (
    "continent",
    "continent_name",
    "country",
    "country_name",
    "region",
    "region_code",
    "city",
    "postal_code",
    "latitude",
    "longitude",
    "accuracy_radius",
    "timezone",
)
ASN_FIELDS = ("asn", "name", "domain", "type", "prefix", "country", "rpki_status")
COMPANY_FIELDS = ("name", "domain", "type", "country")
ABUSE_FIELDS = ("email", "name", "phone", "address", "country", "network")


# The refusals the SDK has a preset for, by the status the API answers them with.
STATUS_PRESETS = {
    400: PluginException.Preset.BAD_REQUEST,
    401: PluginException.Preset.API_KEY,
    403: PluginException.Preset.UNAUTHORIZED,
}


class VPNDetectionAPI:
    def __init__(self, api_key: str, logger):
        self.api_key = (api_key or "").strip()
        self.logger = logger

    def lookup(self, address: str) -> dict:
        address = parse_address(address)
        if not self.api_key:
            raise PluginException(
                cause="No VPNDetection API key is set.",
                assistance="Add your API key, from https://vpndetection.io, to the connection.",
            )
        response = self._get(address)
        raise_for_status(response)
        return to_output(parse_json(response))

    def _get(self, address: str):
        # The key goes in a header, never in the URL, where it would end up in logs.
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        try:
            return requests.request("GET", API_URL + address, headers=headers, timeout=TIMEOUT)
        except requests.exceptions.Timeout as error:
            raise PluginException(preset=PluginException.Preset.TIMEOUT, data=error)
        except requests.exceptions.RequestException as error:
            raise PluginException(preset=PluginException.Preset.CONNECTION_ERROR, data=error)


def parse_address(address: str) -> str:
    """The address as the API path takes it. A scope ID is refused: what follows its % would reach the URL."""
    text = str(address).strip()
    try:
        if "%" in text:
            raise ValueError(text)
        return str(ipaddress.ip_address(text))
    except ValueError:
        raise PluginException(
            cause=f"'{address}' is not a valid IP address.",
            assistance="Provide an IPv4 or IPv6 address, such as 185.220.101.1.",
        )


def raise_for_status(response) -> None:
    status = response.status_code
    if status == 200:
        return
    if status == 429:
        # With Retry-After it is a burst, retried after the wait; without, the organization's quota is used until it
        # resets, which spacing out requests won't change.
        if response.headers.get("Retry-After"):
            raise PluginException(preset=PluginException.Preset.RATE_LIMIT, data=response.text)
        raise PluginException(
            cause="The organization's VPNDetection quota is used until it resets.",
            assistance="Check the usage in your VPNDetection account, or wait for the quota to reset.",
            data=response.text,
        )
    if status in STATUS_PRESETS:
        raise PluginException(preset=STATUS_PRESETS[status], data=response.text)
    preset = PluginException.Preset.SERVER_ERROR if status >= 500 else PluginException.Preset.UNKNOWN
    raise PluginException(preset=preset, data=response.text)


def parse_json(response) -> dict:
    try:
        data = response.json()
    except ValueError as error:
        raise PluginException(preset=PluginException.Preset.INVALID_JSON, data=error)
    if not isinstance(data, dict):
        raise PluginException(preset=PluginException.Preset.INVALID_JSON, data=response.text)
    return data


def _value(value):
    """A field's value, or None when the API left it empty."""
    if value is None or value == "" or (isinstance(value, (dict, list)) and not value):
        return None
    return value


def _object(data: dict, key: str, fields: tuple) -> dict:
    source = data.get(key) if isinstance(data.get(key), dict) else {}
    return {field: source[field] for field in fields if _value(source.get(field)) is not None}


def to_output(data: dict) -> dict:
    """The action's output from an API answer: the flags it holds, and each object without its empty fields."""
    output = {"ip": data.get("ip", "")}
    for flag in CORE_FLAGS:
        output[flag] = data.get(flag) is True
    for flag in COVERED_FLAGS:
        if isinstance(data.get(flag), bool):
            output[flag] = data[flag]
    output["partial"] = not output["is_bogon"] and any(not isinstance(data.get(flag), bool) for flag in COVERED_FLAGS)
    for detection in DETECTIONS:
        if data.get(f"is_{detection}") is True and (details := _object(data, detection, DETECTION_FIELDS)):
            output[detection] = details
    for key, fields in (
        ("location", LOCATION_FIELDS),
        ("company", COMPANY_FIELDS),
        ("abuse", ABUSE_FIELDS),
    ):
        if details := _object(data, key, fields):
            output[key] = details
    asn = _object(data, "asn", ASN_FIELDS)
    if asn.get("asn"):
        output["asn"] = asn
    if _value(data.get("hostname")) is not None:
        output["hostname"] = data["hostname"]
    return output
