import base64
from enum import Enum
import json
from logging import Logger
from typing import Any, Optional
import xmltodict
import requests
from urllib.parse import urlparse
from requests.auth import HTTPBasicAuth, AuthBase

from insightconnect_plugin_runtime.exceptions import PluginException

from icon_servicenow.util.error_messages import MISSING_CREDENTIALS
from icon_servicenow.util.validators import validate_record_identifier

# Length of a response body quoted in an error, enough to show what the page is without the whole of it
MAX_RESPONSE_TEXT = 500


class BearerAuth(AuthBase):
    """
    Authentication class for Bearer auth
    """

    def __init__(self, access_token: str):
        self.access_token = access_token

    def __call__(self, request: requests.Request) -> requests.Request:
        request.headers["Authorization"] = f"Bearer {self.access_token}"
        return request


class AuthenticationType(Enum):
    basic = "basic"
    oauth = "oauth"


class RequestHelper(object):
    def __init__(
        self,
        username: str,
        password: str,
        client_id: Optional[str],
        client_secret: Optional[str],
        auth_type: AuthenticationType,
        base_url: str,
        logger: Logger,
        ssl_verify: bool,
    ):
        """
        Creates a new instance of RequestHelper
        :param username: Username for ServiceNow
        :param password: Password for ServiceNow
        :param client_id: Client ID for OAuth app
        :param client_secret: Client Secret for OAuth app
        :param auth_type: Authentication type to use for requests
        :param base_url: Base URL for API
        :param logger: Logger object available to Komand actions/triggers, usually self.logger
        :param ssl_verify: Whether to verify the SSL certificate of the ServiceNow instance
        :return: RequestHelper object
        """
        self.username = username
        self.password = password
        self.client_id = client_id
        self.client_secret = client_secret
        self.auth_type = auth_type
        self.base_url = base_url
        self.logger = logger
        self.ssl_verify = ssl_verify

    @staticmethod
    def _read_resource(response: requests.Response, content_type: str, raw_response: bool = False) -> Any:
        """
        Reads the body of a successful response according to the content type it came back in

        :param response: Response received from ServiceNow
        :param content_type: Content type the response reports
        :param raw_response: Whether the body is a file rather than an API response, returned as it was received
        :return: Parsed body, or None for a response that carries none
        """
        if response.status_code == 204 or not response.content:
            return None

        if raw_response:
            return response.content

        if "application/json" in content_type:
            try:
                return response.json()
            except json.decoder.JSONDecodeError:
                raise PluginException(preset=PluginException.Preset.INVALID_JSON, data=response.text)
        if "xml" in content_type:
            return xmltodict.parse(response.content).get("response", {})

        # The API answers in JSON or XML only. Anything else - most often the HTML page ServiceNow serves
        # with a 200 for a URL outside the API, or for a login it redirects to - is not an API response.
        url = getattr(response, "url", None)
        path = urlparse(url).path if isinstance(url, str) else ""
        raise PluginException(
            cause=f"Received a response in content type '{content_type or 'not provided'}' rather than JSON "
            f"from {path or 'ServiceNow'}.",
            assistance="ServiceNow answers with a web page rather than an API response when the request does "
            "not reach its API. Verify that the ServiceNow Instance in the connection is the instance name "
            "only - 'example' for https://example.service-now.com - and that the instance is reachable.",
            data=(response.text or "")[:MAX_RESPONSE_TEXT],
        )

    def make_request(
        self,
        endpoint,
        method,
        payload=None,
        params=None,
        data=None,
        content_type="application/json",
        raw_response=False,
    ):
        try:
            request_method = getattr(requests, method.lower())

            headers = {"Content-Type": content_type, "Accept": "application/json"}

            if not params:
                params = {}

            if self.auth_type == AuthenticationType.basic:
                auth_mechanism = HTTPBasicAuth(username=self.username, password=self.password)
            else:
                oauth_token = self._get_oauth_token()
                auth_mechanism = BearerAuth(access_token=oauth_token)

            response = request_method(
                url=endpoint,
                headers=headers,
                params=params,
                json=payload,
                data=data,
                auth=auth_mechanism,
                verify=self.ssl_verify,
            )
        except requests.RequestException as error:
            self.logger.error(error)
            raise

        if response.status_code in range(200, 300):
            content_type = response.headers.get("Content-Type", "")
            self.logger.info(f"Response received in content-type {content_type}")

            return {
                "resource": self._read_resource(response, content_type, raw_response),
                "status": response.status_code,
                "content-type": content_type,
            }

        try:
            error = response.json()
        except json.decoder.JSONDecodeError:
            raise PluginException(preset=PluginException.Preset.INVALID_JSON, data=response.text)

        raise PluginException(
            cause="Error in API request to ServiceNow. ",
            assistance=f"Status code: {response.status_code}, Error: {error}",
        )

    @staticmethod
    def get_attachment(connection, sys_id):
        attachment_id = validate_record_identifier(sys_id, "attachment ID")
        response = connection.request.make_request(
            f"{connection.attachment_url}/{attachment_id}/file", "get", raw_response=True
        )
        resource = response.get("resource")

        if not resource:
            return ""

        if isinstance(resource, bytes):
            result = resource
        elif isinstance(resource, dict):
            try:
                result = json.dumps(resource).encode("utf-8")
            except TypeError:
                raise PluginException(PluginException.Preset.INVALID_JSON, data=resource)
        else:
            raise PluginException(PluginException.Preset.UNKNOWN, data=resource)

        return str(base64.b64encode(result), "utf-8")

    def _get_oauth_token(self) -> str:
        """
        Sends a POST request to an OAuth server, automatically determining 'grant_password'

        - If `username` and `password` are provided, grant_type = 'password'
        - If `username` and `password` are not provided, grant_type = 'client_credentials'
        """

        if not self.client_id and not self.client_secret:
            raise PluginException(status_code=400, cause=MISSING_CREDENTIALS)

        # Automatic grant_type detection
        if self.username and self.password:
            grant_type = "password"
        else:
            grant_type = "client_credentials"

        # Building the payload
        payload = {
            "grant_type": grant_type,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
        }

        if grant_type == "password":
            payload["username"] = self.username
            payload["password"] = self.password

        response = requests.post(
            url=f"{self.base_url}oauth_token.do",
            data=payload,
            timeout=30,
        )

        if response.status_code != 200:
            error_message = "unknown"
            if response.status_code == 401:
                error_message = response.json().get("error_description", "unauthorized")
            raise PluginException(
                cause=f"Error while trying to retrieve new OAuth token: {error_message}",
                assistance="Ensure credentials and ServiceNow endpoint are correct.",
            )
        try:
            access_token = response.json()["access_token"]
        except KeyError:
            raise PluginException(
                cause="Access token was not present in OAuth token response!", assistance="API may have changed"
            )

        return access_token
