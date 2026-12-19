import insightconnect_plugin_runtime

from insightconnect_plugin_runtime.telemetry import auto_instrument

from .schema import QueryTelemetryInput, QueryTelemetryOutput, Input, Output, Component

# Custom imports below
import ipaddress
from insightconnect_plugin_runtime.exceptions import PluginException
from icon_dectrax.util.api import request_get


class QueryTelemetry(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="query_telemetry",
            description=Component.DESCRIPTION,
            input=QueryTelemetryInput(),
            output=QueryTelemetryOutput(),
        )

    @auto_instrument
    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        ip = params.get(Input.IP)
        # END INPUT BINDING - DO NOT REMOVE

        raw_ip = str(ip).strip() if ip is not None else ""
        try:
            normalized_ip = str(ipaddress.ip_address(raw_ip))
        except ValueError as err:
            raise PluginException(
                cause=f"Invalid IP address provided: {raw_ip!r}.",
                assistance="Please provide a valid IPv4 or IPv6 address.",
                data=raw_ip,
            ) from err

        url = f"{self.connection.base_url}/api/intel/ip/{normalized_ip}"

        data, response = request_get(
            url,
            headers=self.connection.headers,
            verify=self.connection.verify,
            network_error_cause=f"Network error querying telemetry for IP {normalized_ip}",
            network_error_assistance="Check that DECTRAX is reachable.",
        )

        if not isinstance(data, dict):
            raise PluginException(
                cause=f"Unexpected JSON structure from DECTRAX API (HTTP {response.status_code}).",
                assistance="Expected a JSON object from /api/intel/ip/{ip}.",
                data=response.text,
            )

        if "recent_events" not in data:
            raise PluginException(
                cause=f"Missing 'recent_events' key in DECTRAX API response (HTTP {response.status_code}).",
                assistance="Expected /api/intel/ip/{ip} to return a JSON object containing a 'recent_events' list.",
                data=response.text,
            )

        events = data["recent_events"]
        if not isinstance(events, list):
            raise PluginException(
                cause=f"Unexpected 'recent_events' type in DECTRAX API response (HTTP {response.status_code}).",
                assistance="Expected 'recent_events' to be a list of telemetry events.",
                data=response.text,
            )

        protocols = sorted(
            {str(ev.get("protocol")).lower() for ev in events if isinstance(ev, dict) and ev.get("protocol")}
        )
        return {
            Output.FOUND: bool(events),
            Output.EVENTS_COUNT: len(events),
            Output.PROTOCOLS: protocols,
        }
