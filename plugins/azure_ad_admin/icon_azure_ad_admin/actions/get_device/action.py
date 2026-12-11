import insightconnect_plugin_runtime
from insightconnect_plugin_runtime.helper import clean

from .schema import GetDeviceInput, GetDeviceOutput, Input, Output, Component

# Custom imports below
from ...util.api_utils import raise_for_status
from ...util.constants import Endpoint


class GetDevice(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="get_device", description=Component.DESCRIPTION, input=GetDeviceInput(), output=GetDeviceOutput()
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        device_id = params.get(Input.DEVICEID)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        response = self.connection.graph_request(
            method="GET",
            path=Endpoint.DEVICE_ID.format(device_id=device_id),
            tenant_override=tenant_override,
        )
        raise_for_status(response)
        device = response.json()
        return {Output.DEVICE: clean(device)}
