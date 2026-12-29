import json
import logging
import os
import sys

sys.path.append(os.path.abspath("../"))

from insightconnect_plugin_runtime.action import Action

from icon_ip2location_io.connection.connection import Connection

API_KEY = "9de5069c5afe602b2ea0a04b66beb2c0"
API_URL = "https://api.ip2location.io/"


class MockResponse:
    def __init__(self, status_code: int, filename: str = None, text: str = ""):
        self.status_code = status_code
        self.text = Util.read_file_to_string(f"responses/{filename}") if filename else text

    def json(self):
        return json.loads(self.text)


class Util:
    @staticmethod
    def default_connector(action: Action, api_key: str = API_KEY) -> Action:
        connection = Connection()
        connection.logger = logging.getLogger("connection logger")
        connection.connect({"api_key": {"secretKey": api_key}} if api_key is not None else {})
        action.connection = connection
        action.logger = logging.getLogger("action logger")
        return action

    @staticmethod
    def read_file_to_string(filename: str) -> str:
        with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), filename), "r", encoding="utf-8") as file:
            return file.read()

    @staticmethod
    def read_file_to_dict(filename: str) -> dict:
        return json.loads(Util.read_file_to_string(filename))

    @staticmethod
    def mock_request(url: str, params: dict = None, headers: dict = None, timeout: int = None) -> MockResponse:
        if url != API_URL:
            raise NotImplementedError(f"No mock for {url}")
        authorization = (headers or {}).get("Authorization")
        if authorization is not None and authorization != f"Bearer {API_KEY}":
            return MockResponse(401, "invalid_key.json.resp")
        address = (params or {}).get("ip")
        if address == "8.8.8.8":
            return MockResponse(200, "lookup_ipv4.json.resp" if authorization is None else "lookup_ipv4_key.json.resp")
        if address == "2001:4860:4860::8888":
            return MockResponse(200, "lookup_ipv6.json.resp")
        if address == "198.51.100.1":
            return MockResponse(429, "quota_exceeded.json.resp")
        if address == "198.51.100.2":
            return MockResponse(502, text="<html>Bad Gateway</html>")
        if address == "198.51.100.3":
            return MockResponse(402, "insufficient_credits.json.resp")
        if address == "198.51.100.4":
            return MockResponse(403, "blocked_ip.json.resp")
        if address == "198.51.100.5":
            return MockResponse(403, text="<html>Forbidden</html>")
        if address == "1.1.1.1":
            return MockResponse(200, "integer_coordinates.json.resp")
        return MockResponse(400, "invalid_ip.json.resp")
