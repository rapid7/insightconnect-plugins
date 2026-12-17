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
        request_params = {"limit": limit} if limit else {}

        data, response = request_get(
            url,
            headers=self.connection.headers,
            verify=self.connection.verify,
            params=request_params,
            status_error_assistance="Please verify API credentials and instance health.",
        )

        if isinstance(data, dict):
            raw_items = data.get("attacks") if "attacks" in data else data.get("attackers")
            if raw_items is None:
                raw_items = []
        elif isinstance(data, list):
            raw_items = data
        else:
            raise PluginException(
                cause=f"Unexpected JSON structure from DECTRAX API (HTTP {response.status_code}).",
                assistance="Expected a JSON object or list of recent attack events.",
                data=response.text,
            )

        if not isinstance(raw_items, list):
            raise PluginException(
                cause=f"Unexpected attacker list type from DECTRAX API (HTTP {response.status_code}).",
                assistance="Expected a list in the API response.",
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
