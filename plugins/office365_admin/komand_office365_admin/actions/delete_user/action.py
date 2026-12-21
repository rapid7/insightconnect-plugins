import insightconnect_plugin_runtime
from .schema import DeleteUserInput, DeleteUserOutput, Input, Output, Component

# Custom imports below
import requests
from insightconnect_plugin_runtime.exceptions import PluginException


class DeleteUser(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="delete_user",
            description=Component.DESCRIPTION,
            input=DeleteUserInput(),
            output=DeleteUserOutput(),
        )

    def run(self, params={}):
        user_principal_name = params.get(Input.USER_PRINCIPAL_NAME)
        token = self.connection.access_token

        base_url = f"https://graph.microsoft.com/beta/users/{user_principal_name}"
        headers = {"Authorization": f"Bearer {token}"}

        try:
            response = requests.delete(base_url, headers=headers, timeout=60)
        except requests.RequestException as error:
            raise PluginException(
                cause=f"There was an issue with the Delete User request. Double-check the username: {user_principal_name}",
                data=str(error),
            )
        if response.status_code == 204:
            success = True
            return {Output.SUCCESS: success}
        else:
            raise PluginException(
                cause=f"The response from Office365 indicated something went wrong: {response.status_code}",
                data=response.text,
            )
