import insightconnect_plugin_runtime

from insightconnect_plugin_runtime.telemetry import auto_instrument

from .schema import GetEdlFeedInput, GetEdlFeedOutput, Output, Component

# Custom imports below
from icon_dectrax.util.api import request_get


class GetEdlFeed(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="get_edl_feed",
            description=Component.DESCRIPTION,
            input=GetEdlFeedInput(),
            output=GetEdlFeedOutput(),
        )

    @auto_instrument
    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        # END INPUT BINDING - DO NOT REMOVE

        url = f"{self.connection.base_url}/feeds/blocklist/critical.txt"

        response = request_get(
            url,
            headers=self.connection.headers,
            verify=self.connection.verify,
            network_error_cause="Network error downloading EDL feed",
            network_error_assistance="Check network connectivity and firewall rules.",
            status_error_assistance="Please verify that the Server URL and API Key are valid.",
            expect_json=False,
        )

        return {
            Output.FEED_CONTENT: response.text,
            Output.SUCCESS: True,
        }
