import insightconnect_plugin_runtime
from .schema import (
    ForceUserToChangePasswordInput,
    ForceUserToChangePasswordOutput,
    Input,
    Output,
    Component,
)

# Custom imports below
from icon_azure_ad_admin.util.identity import encode_user_identifier
from icon_azure_ad_admin.util.constants import Endpoint
from insightconnect_plugin_runtime.exceptions import PluginException


class ForceUserToChangePassword(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="force_user_to_change_password",
            description=Component.DESCRIPTION,
            input=ForceUserToChangePasswordInput(),
            output=ForceUserToChangePasswordOutput(),
        )

    def run(self, params={}):
        user_id = params.get(Input.USER_ID)
        tenant_override = params.get(Input.TENANT_OVERRIDE)
        endpoint = Endpoint.USER_ID.format(user_id=encode_user_identifier(user_id))

        self.logger.info(f"Enabling user: {user_id}")

        data = {"passwordProfile": {"forceChangePasswordNextSignIn": True}}
        result = self.connection.graph_request("PATCH", endpoint, tenant_override=tenant_override, json=data)

        if not result.status_code == 204:
            raise PluginException(
                cause="Force User to Change Password failed.",
                assistance="Unexpected return code from server.",
                data=result.text,
            )

        return {Output.SUCCESS: True}
