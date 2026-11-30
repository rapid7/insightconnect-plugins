import insightconnect_plugin_runtime
from .schema import ConnectionSchema

# Custom imports below

from greynoise.api import APIConfig, GreyNoise
from greynoise.exceptions import RateLimitError, RequestFailure
from insightconnect_plugin_runtime.exceptions import ConnectionTestException


class Connection(insightconnect_plugin_runtime.Connection):
    def __init__(self):
        super(self.__class__, self).__init__(input=ConnectionSchema())
        self.api_key = None
        self.server = None
        self.user_agent = None
        self.gn_client = None

    def connect(self, params):
        self.api_key = params.get("credentials").get("secretKey", "")
        self.server = "https://api.greynoise.io"
        self.user_agent = f"rapid7-insightconnect-v{self.meta.version}"
        api_config = APIConfig(
            api_key=self.api_key,
            api_server=self.server,
            integration_name=self.user_agent,
        )
        self.gn_client = GreyNoise(api_config)
        self.logger.info("Connect: Connecting...")

    def test(self):
        try:
            resp = self.gn_client.test_connection()

        except RateLimitError as error:
            raise ConnectionTestException(
                preset=ConnectionTestException.Preset.RATE_LIMIT, data=str(error)
            )

        except RequestFailure as error:
            if error.args[0] == 401:
                raise ConnectionTestException(
                    preset=ConnectionTestException.Preset.API_KEY, data=error.args[1]
                )
            elif error.args[0] == 500:
                raise ConnectionTestException(
                    preset=ConnectionTestException.Preset.SERVER_ERROR,
                    data=error.args[1],
                )

        return resp
