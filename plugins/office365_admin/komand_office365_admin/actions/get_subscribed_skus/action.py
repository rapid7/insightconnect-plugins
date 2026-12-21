import insightconnect_plugin_runtime
from .schema import GetSubscribedSkusInput, GetSubscribedSkusOutput, Input, Output, Component

# Custom imports below
import requests
from insightconnect_plugin_runtime.exceptions import PluginException


class GetSubscribedSkus(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="get_subscribed_skus",
            description=Component.DESCRIPTION,
            input=GetSubscribedSkusInput(),
            output=GetSubscribedSkusOutput(),
        )

    def run(self, params={}):  # pylint: disable=unused-argument
        token = self.connection.access_token

        base_url = "https://graph.microsoft.com/v1.0/subscribedSkus/"
        headers = {"Authorization": f"Bearer {token}"}

        try:
            response = requests.get(base_url, headers=headers, timeout=60)
        except requests.RequestException as error:
            raise PluginException(
                cause="There was an issue with the Get Subscribed SKUs request.",
                data=str(error),
            )
        if response.status_code == 200:
            return {Output.SKU_ITEM: response.json()["value"]}
        else:
            raise PluginException(
                cause=f"The response from Office365 indicated something went wrong: {response.status_code}",
                data=response.text,
            )
