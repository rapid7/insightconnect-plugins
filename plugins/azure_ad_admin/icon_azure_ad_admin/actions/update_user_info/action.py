import insightconnect_plugin_runtime
from .schema import UpdateUserInfoInput, UpdateUserInfoOutput, Input, Output, Component

# Custom imports below
from icon_azure_ad_admin.util.identity import encode_user_identifier
from icon_azure_ad_admin.util.constants import Endpoint
from insightconnect_plugin_runtime.exceptions import PluginException


class UpdateUserInfo(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="update_user_info",
            description=Component.DESCRIPTION,
            input=UpdateUserInfoInput(),
            output=UpdateUserInfoOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        city = params.get(Input.CITY)
        country = params.get(Input.COUNTRY)
        dept = params.get(Input.DEPARTMENT)
        job_title = params.get(Input.JOB_TITLE)
        state = params.get(Input.STATE)
        user_id = params.get(Input.USER_ID)
        user_type = params.get(Input.USER_TYPE)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        payload = {}
        # only add value if its filled out so we dont null out an existing feild
        if city:
            payload["city"] = city
        if country:
            payload["country"] = country
        if dept:
            payload["department"] = dept
        if job_title:
            payload["jobTitle"] = job_title
        if state:
            payload["state"] = state
        if user_type:
            payload["userType"] = user_type

        self.logger.info(f"Updating info for user: {user_id}")
        endpoint = Endpoint.USER_ID.format(user_id=encode_user_identifier(user_id))
        result = self.connection.graph_request("PATCH", endpoint, tenant_override=tenant_override, json=payload)

        if result.status_code not in range(200, 209):
            raise PluginException(preset=PluginException.Preset.UNKNOWN, data=result.text)
        return {Output.SUCCESS: True}
