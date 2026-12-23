import insightconnect_plugin_runtime
from .schema import CreateChangeRequestInput, CreateChangeRequestOutput, Input, Output, Component

# Custom imports below
from insightconnect_plugin_runtime.exceptions import PluginException


class CreateChangeRequest(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="create_change_request",
            description=Component.DESCRIPTION,
            input=CreateChangeRequestInput(),
            output=CreateChangeRequestOutput(),
        )

    def run(self, params={}):
        additional_fields = params.get(Input.ADDITIONAL_FIELDS)
        response = self.connection.request.make_request(
            self.connection.change_request_url, "POST", payload=additional_fields
        )

        resource = response.get("resource")
        result = resource.get("result") if isinstance(resource, dict) else None

        if not result:
            raise PluginException(
                cause="Error: Create Change Request failed - no change request returned.",
                assistance=f"Response: {response}",
            )

        return {Output.SUCCESS: True}
