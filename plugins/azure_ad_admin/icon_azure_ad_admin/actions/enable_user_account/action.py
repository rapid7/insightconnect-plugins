import insightconnect_plugin_runtime

# Custom imports below
from icon_azure_ad_admin.util.identity import encode_user_identifier
from icon_azure_ad_admin.util.constants import Endpoint
from insightconnect_plugin_runtime.exceptions import PluginException

from .schema import EnableUserAccountInput, EnableUserAccountOutput, Input, Output, Component


class EnableUserAccount(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="enable_user_account",
            description=Component.DESCRIPTION,
            input=EnableUserAccountInput(),
            output=EnableUserAccountOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        user_id = params.get(Input.USER_ID)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        endpoint = Endpoint.USER_ID.format(user_id=encode_user_identifier(user_id))

        self.logger.info(f"Enabling user: {user_id}")

        data = {"accountEnabled": True}
        result = self.connection.graph_request("PATCH", endpoint, tenant_override=tenant_override, json=data)

        if not result.status_code == 204:
            raise PluginException(
                cause="Enable user failed.",
                assistance="Unexpected return code from server.",
                data=result.text,
            )

        return {Output.SUCCESS: True}
