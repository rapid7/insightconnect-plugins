import insightconnect_plugin_runtime
from .schema import ConnectionSchema

# Custom imports below
import requests
from insightconnect_plugin_runtime.exceptions import ConnectionTestException


class Connection(insightconnect_plugin_runtime.Connection):
    def __init__(self):
        super(self.__class__, self).__init__(input=ConnectionSchema())

    def connect(self, params):
        tenant_id = params.get("tenant_id")
        self.tenant_id = tenant_id
        app_id = params.get("app_id")
        app_secret = params.get("app_secret").get("token")

        base_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/token"
        resource_url = "https://graph.microsoft.com"
        grant_type = "client_credentials"
        scope = resource_url + "/" + grant_type
        body = {
            "grant_type": grant_type,
            "client_id": app_id,
            "client_secret": app_secret,
            "scope": scope,
            "resource": resource_url,
        }

        self.logger.info("Connect: Connecting...")

        response = requests.post(base_url, data=body, timeout=60)

        if response.status_code in range(400, 499):
            raise ConnectionTestException(
                cause=f"There was a issue with the App Secret. Office365 returned a 4xx response: {response.status_code}",
                data=response.text,
            )
        if response.status_code not in range(200, 299):
            raise ConnectionTestException(
                cause=f"Office365 returned a non-2xx response: {response.status_code}",
                data=response.text,
            )

        js = response.json()
        try:
            self.access_token = js["access_token"]
        except KeyError:
            raise ConnectionTestException(cause=f"Response from server was: {js}")
