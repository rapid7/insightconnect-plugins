import insightconnect_plugin_runtime
from .schema import LookupUserByEmailInput, LookupUserByEmailOutput, Input, Output, Component

# Custom imports below
import requests
from insightconnect_plugin_runtime.exceptions import PluginException


class LookupUserByEmail(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="lookup_user_by_email",
            description=Component.DESCRIPTION,
            input=LookupUserByEmailInput(),
            output=LookupUserByEmailOutput(),
        )

    def run(self, params={}):
        # required param, so we can assume it exists
        email_address = params.get(Input.EMAIL_ADDRESS)
        token = self.connection.access_token

        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        base_url = f"https://graph.microsoft.com/v1.0/{self.connection.tenant_id}/users"
        # OData string literals escape a single quote by doubling it; requests URL-encodes the filter
        escaped_email = email_address.replace("'", "''")
        query = {"$filter": f"userPrincipalName eq '{escaped_email}'"}

        try:
            response = requests.get(base_url, headers=headers, params=query, timeout=60)
        except requests.RequestException as error:
            raise PluginException("Error with the Lookup User by Email request.", data=str(error))

        try:
            # this will throw any 4xx error
            response.raise_for_status()
        except requests.HTTPError:
            raise PluginException(
                f"The response from Office365 indicated something went wrong: {response.status_code}",
                data=response.text,
            )
        return {Output.USER: response.json()}
