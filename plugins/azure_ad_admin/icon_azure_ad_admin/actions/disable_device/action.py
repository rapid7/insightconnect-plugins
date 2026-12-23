import insightconnect_plugin_runtime
from .schema import DisableDeviceInput, DisableDeviceOutput, Input, Output, Component

# Custom imports below
from icon_azure_ad_admin.util.api_utils import raise_for_status
from icon_azure_ad_admin.util.constants import Endpoint


class DisableDevice(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="disable_device",
            description=Component.DESCRIPTION,
            input=DisableDeviceInput(),
            output=DisableDeviceOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        device_id = params.get(Input.DEVICEID)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        response = self.connection.graph_request(
            method="PATCH",
            path=Endpoint.DEVICE_ID.format(device_id=device_id),
            tenant_override=tenant_override,
            json={"accountEnabled": False},
        )
        raise_for_status(response)
        return {Output.SUCCESS: True}
