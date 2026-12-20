import insightconnect_plugin_runtime
from .schema import ConnectionSchema, Input

# Custom imports below
import requests
from insightconnect_plugin_runtime.exceptions import ConnectionTestException


class Connection(insightconnect_plugin_runtime.Connection):
    def __init__(self):
        super(self.__class__, self).__init__(input=ConnectionSchema())
        self.base_url = None
        self.headers = None
        self.token = ""
        self.verify = True

    def connect(self, params):
        self.logger.info("Connect: Connecting...")
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        self.api_key = params.get(Input.API_KEY)
        self.ssl_verify = params.get(Input.SSL_VERIFY, True)
        self.url = params.get(Input.URL)
        # END INPUT BINDING - DO NOT REMOVE

        self.base_url = (self.url or "https://api.grid.dectrax.com").strip().rstrip("/")
        self.verify = self.ssl_verify
        raw_token = self.api_key.get("secretKey") if isinstance(self.api_key, dict) else self.api_key
        self.token = str(raw_token).strip() if raw_token else ""
        self.headers = {
            "User-Agent": "Rapid7-InsightConnect-DECTRAX/1.0.0",
            "Accept": "application/json",
        }
        if self.token:
            self.headers["Authorization"] = f"Bearer {self.token}"

    def test(self):
        if not self.token:
            raise ConnectionTestException(
                preset=ConnectionTestException.Preset.API_KEY,
                data="Missing API key in connection parameters.",
            )

        test_url = f"{self.base_url}/api/nodes"
        try:
            response = requests.get(test_url, headers=self.headers, verify=self.verify, timeout=10)
        except requests.exceptions.RequestException as err:
            raise ConnectionTestException(
                cause=f"Could not connect to DECTRAX instance: {err}",
                assistance="Please check that the server is reachable and SSL configuration is correct.",
                data=str(err),
            ) from err

        if response.status_code == 200:
            return {"success": True}
        if response.status_code in [401, 403]:
            raise ConnectionTestException(
                preset=ConnectionTestException.Preset.API_KEY,
                data=response.text,
            )
        raise ConnectionTestException(
            cause=f"DECTRAX returned non-200 status code: {response.status_code}.",
            assistance="Please verify the Server URL and API key.",
            data=response.text,
        )
