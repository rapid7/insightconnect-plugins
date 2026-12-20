import insightconnect_plugin_runtime

from insightconnect_plugin_runtime.telemetry import auto_instrument

from .schema import GetAttackerIpsInput, GetAttackerIpsOutput, Input, Output, Component

# Custom imports below
from insightconnect_plugin_runtime.exceptions import PluginException
from icon_dectrax.util.api import request_get


class GetAttackerIps(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="get_attacker_ips",
            description=Component.DESCRIPTION,
            input=GetAttackerIpsInput(),
            output=GetAttackerIpsOutput(),
        )

    @auto_instrument
    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        limit = params.get(Input.LIMIT, 100)
        # END INPUT BINDING - DO NOT REMOVE

        url = f"{self.connection.base_url}/api/attacks/recent"
        # /api/attacks/recent limits raw events before IP deduplication; fetch extra events
        # so deduplicating returns up to `limit` unique attacker IPs when duplicates exist.
        fetch_limit = min(max(limit * 5, 100), 1000) if isinstance(limit, int) and limit > 0 else 100
        request_params = {"limit": fetch_limit}

        data, response = request_get(
            url,
            headers=self.connection.headers,
            verify=self.connection.verify,
            params=request_params,
            status_error_assistance="Please verify API credentials and instance health.",
        )

        if not isinstance(data, dict) or "attacks" not in data:
            raise PluginException(
                cause=f"Unexpected JSON structure from DECTRAX API (HTTP {response.status_code}).",
                assistance="Expected /api/attacks/recent to return a JSON object containing an 'attacks' list.",
                data=response.text,
            )

        raw_items = data["attacks"]
        if not isinstance(raw_items, list):
            raise PluginException(
                cause=f"Unexpected 'attacks' type from DECTRAX API (HTTP {response.status_code}).",
                assistance="Expected 'attacks' to be a list of attack events.",
                data=response.text,
            )

        attackers = []
        seen = set()
        for item in raw_items:
            candidate = item.get("ip") if isinstance(item, dict) else item
            if isinstance(candidate, str) and candidate and candidate not in seen:
                seen.add(candidate)
                attackers.append(candidate)
                if isinstance(limit, int) and limit > 0 and len(attackers) >= limit:
                    break

        return {
            Output.ATTACKERS: attackers,
            Output.COUNT: len(attackers),
        }
