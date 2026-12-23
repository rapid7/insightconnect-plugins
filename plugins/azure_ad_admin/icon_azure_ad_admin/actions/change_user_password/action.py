import insightconnect_plugin_runtime
from insightconnect_plugin_runtime.exceptions import PluginException

from .schema import ChangeUserPasswordInput, ChangeUserPasswordOutput, Input, Output, Component
from ...util.constants import Endpoint
from ...util.identity import encode_user_identifier


class ChangeUserPassword(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="change_user_password",
            description=Component.DESCRIPTION,
            input=ChangeUserPasswordInput(),
            output=ChangeUserPasswordOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        user_id = params.get(Input.USER_ID)
        new_password = params.get(Input.NEW_PASSWORD)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        endpoint = Endpoint.USER_ID.format(user_id=encode_user_identifier(user_id))

        self.logger.info(f"Enabling user: {user_id}")

        data = {"passwordProfile": {"password": new_password}}
        result = self.connection.graph_request("PATCH", endpoint, tenant_override=tenant_override, json=data)

        if not result.status_code == 204:
            raise PluginException(
                cause="Change User Password failed. Check your permissions.",
                assistance="Unexpected return code from server.",
                data=result.text,
            )

        return {Output.SUCCESS: True}
