import insightconnect_plugin_runtime
from .schema import DeleteDeviceInput, DeleteDeviceOutput, Input, Output, Component

# Custom imports below
from icon_azure_ad_admin.util.api_utils import raise_for_status
from icon_azure_ad_admin.util.constants import Endpoint


class DeleteDevice(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="delete_device",
            description=Component.DESCRIPTION,
            input=DeleteDeviceInput(),
            output=DeleteDeviceOutput(),
        )

    def run(self, params={}):
        tenant_override = params.get(Input.TENANT_OVERRIDE)
        response = self.connection.graph_request(
            method="DELETE",
            path=Endpoint.DEVICE_ID.format(device_id=params.get(Input.DEVICEID)),
            tenant_override=tenant_override,
        )
        raise_for_status(response)
        return {Output.SUCCESS: True}
