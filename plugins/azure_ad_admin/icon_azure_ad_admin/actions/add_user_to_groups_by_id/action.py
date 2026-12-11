import insightconnect_plugin_runtime
from .schema import AddUserToGroupsByIdInput, AddUserToGroupsByIdOutput, Input, Output, Component

# Custom imports below
from icon_azure_ad_admin.util.get_user_info import get_user_info
from insightconnect_plugin_runtime.exceptions import PluginException


class AddUserToGroupsById(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="add_user_to_groups_by_id",
            description=Component.DESCRIPTION,
            input=AddUserToGroupsByIdInput(),
            output=AddUserToGroupsByIdOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        group_ids = params.get(Input.GROUP_ID)
        user_id = params.get(Input.USER_ID)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        self.logger.info(f"Getting user info: {user_id}")
        user_response = get_user_info(self.connection, user_id, self.logger, tenant_override)
        user_object = user_response.json()
        user = {"@odata.id": f"https://graph.microsoft.com/v1.0/users/{user_object.get('id')}"}

        for group_id in group_ids:
            add_to_group_endpoint = f"/groups/{group_id}/members/$ref"
            result = self.connection.graph_request(
                "POST", add_to_group_endpoint, tenant_override=tenant_override, json=user
            )
            if not result.status_code == 204:
                raise PluginException(
                    cause=f"Add User to Group call returned an unexpected response: {result.status_code}",
                    assistance=f"Check that the group id {group_id} and user id {user_id} are correct.",
                    data=result.text,
                )
        return {Output.SUCCESS: True}
