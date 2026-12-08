import insightconnect_plugin_runtime
from .schema import AddUserToGroupInput, AddUserToGroupOutput, Input, Output, Component

# Custom imports below
from icon_azure_ad_admin.util.get_group import get_group
from icon_azure_ad_admin.util.get_user_info import get_user_info
from insightconnect_plugin_runtime.exceptions import PluginException


class AddUserToGroup(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="add_user_to_group",
            description=Component.DESCRIPTION,
            input=AddUserToGroupInput(),
            output=AddUserToGroupOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        group_name = params.get(Input.GROUP_NAME)
        user_id = params.get(Input.USER_ID)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        self.logger.info(f"Getting group info: {group_name}")
        group = get_group(self.connection, group_name, tenant_override)
        group_id = group.get("id")

        self.logger.info(f"Getting user info: {user_id}")
        user_response = get_user_info(self.connection, user_id, self.logger, tenant_override)
        user_object = user_response.json()
        user = {"@odata.id": f"https://graph.microsoft.com/v1.0/users/{user_object.get('id')}"}

        add_to_group_endpoint = f"/groups/{group_id}/members/$ref"
        result = self.connection.graph_request(
            "POST", add_to_group_endpoint, tenant_override=tenant_override, json=user
        )

        if not result.status_code == 204:
            raise PluginException(
                cause=f"Add User to Group call returned an unexpected response: {result.status_code}",
                assistance=f"Check that the group name {group_name} and user id {user_id} are correct.",
                data=result.text,
            )

        return {Output.SUCCESS: True}
