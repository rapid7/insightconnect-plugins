import insightconnect_plugin_runtime
from .schema import RevokeSignInSessionsInput, RevokeSignInSessionsOutput, Input, Output, Component

# Custom imports below
from insightconnect_plugin_runtime.exceptions import PluginException
from icon_azure_ad_admin.util.identity import encode_user_identifier
from icon_azure_ad_admin.util.constants import Endpoint


class RevokeSignInSessions(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="revoke_sign_in_sessions",
            description=Component.DESCRIPTION,
            input=RevokeSignInSessionsInput(),
            output=RevokeSignInSessionsOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        user_id = params.get(Input.USER_ID)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        endpoint = Endpoint.USER_ID.format(user_id=encode_user_identifier(user_id)) + "/revokeSignInSessions"

        self.logger.info(f"Revoking sign in sessions for user: {user_id}")

        result = self.connection.graph_request("POST", endpoint, tenant_override=tenant_override)

        # This is supposed to return 204...however it actually returns 200. The docs make note of this
        # https://docs.microsoft.com/en-us/graph/api/user-revokesigninsessions
        # Thus, I'm just going to look for invalid responses
        if result.status_code >= 400:
            raise PluginException(
                cause="Revoke Sign In Sessions Failed.",
                assistance="Unexpected return code from server.",
                data=result.text,
            )

        return {Output.SUCCESS: True}
