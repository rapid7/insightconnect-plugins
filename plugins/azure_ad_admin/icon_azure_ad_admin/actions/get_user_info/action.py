import insightconnect_plugin_runtime
from .schema import GetUserInfoInput, GetUserInfoOutput, Input, Output, Component

# Custom imports below
from icon_azure_ad_admin.util.identity import encode_user_identifier
from icon_azure_ad_admin.util.constants import Endpoint
import requests
import time
from insightconnect_plugin_runtime.exceptions import PluginException
from icon_azure_ad_admin.util.get_user_info import get_user_info


class GetUserInfo(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="get_user_info",
            description=Component.DESCRIPTION,
            input=GetUserInfoInput(),
            output=GetUserInfoOutput(),
        )

    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        user_id = params.get(Input.USER_ID)
        tenant_override = params.get(Input.TENANT_OVERRIDE, "")
        # END INPUT BINDING - DO NOT REMOVE

        self.logger.info(f"Getting info for user: {user_id}")
        result = get_user_info(self.connection, user_id, self.logger, tenant_override)

        endpoint_for_account_enabled = (
            Endpoint.USER_ID.format(user_id=encode_user_identifier(user_id)) + "?$select=accountEnabled"
        )

        result_enabled = None
        try:
            result_enabled = self.connection.graph_request(
                "GET", endpoint_for_account_enabled, tenant_override=tenant_override
            )
        except requests.exceptions.RequestException:
            for counter in range(1, 6):
                self.logger.info(f"Get user enabled failed, trying again, attempt {counter}.")
                self.logger.info("Sleeping for 5 seconds...")
                time.sleep(5)
                try:
                    self.logger.info("Attempting to get user info.")
                    result_enabled = self.connection.graph_request(
                        "GET", endpoint_for_account_enabled, tenant_override=tenant_override
                    )
                    break  # We didn't get an exception, so break the loop
                except requests.exceptions.RequestException:
                    self.logger.info("Get user info failed.")

        if not result_enabled or not result_enabled.status_code == 200:
            raise PluginException(
                cause="Get User Info failed.",
                assistance="Unexpected response from server.",
                data=str(result),
            )

        try:
            account_enabled = result_enabled.json().get("accountEnabled")
        except Exception as e:
            raise PluginException(PluginException.Preset.INVALID_JSON) from e

        full_result = result.json()
        full_result["accountEnabled"] = account_enabled

        full_result = self._clean_empty_values(full_result)

        return {Output.USER_INFORMATION: full_result}

    def _clean_empty_values(self, input_dict):
        """return_non_empty. Cleans up recusively the dictionary

        :param input_dict:
        :type input_dict: Dict[str, Any]
        :rtype: Dict[Any, Any]
        """
        temp_dict = {}
        for key, value in input_dict.items():
            if value is not None and value != "":
                if isinstance(value, dict):
                    return_dict = self._clean_empty_values(value)
                    if return_dict:
                        temp_dict[key] = return_dict
                elif isinstance(value, list):
                    if len(value) > 0:
                        temp_dict[key] = value
                else:
                    temp_dict[key] = value
        return temp_dict
