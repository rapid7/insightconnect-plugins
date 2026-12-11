import base64
import json
import logging
import random
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List

import requests
from insightconnect_plugin_runtime.exceptions import PluginException
from insightconnect_plugin_runtime.helper import clean

from komand_rapid7_insightidr.connection import Connection
from komand_rapid7_insightidr.util.constants import (
    DEFAULT_ERROR_MESSAGE,
    GATEWAY_UNAUTHORIZED_MESSAGE,
    LABEL_REQUEST_TIMEOUT_SECONDS,
    REQUEST_TIMEOUT_SECONDS,
    RETRY_BACKOFF_SECONDS,
    RETRY_JITTER_SECONDS,
    RETRY_MAX_ATTEMPTS,
    RETRYABLE_POST_ENDPOINT_SUFFIXES,
    RETRYABLE_STATUS_CODES,
)
from komand_rapid7_insightidr.util.util import get_logging_context


def get_label_for_id(label_id: str, url: str, headers: dict, logger: logging.Logger) -> dict:
    # A lookup that keeps failing only drops this label's name, so the query's events are still returned
    for attempt in range(1, RETRY_MAX_ATTEMPTS + 1):
        try:
            response = requests.get(
                f"{url}log_search/management/labels/{label_id}", headers=headers, timeout=LABEL_REQUEST_TIMEOUT_SECONDS
            )
            if response.status_code == 200:
                return {"id": label_id, "name": response.json().get("label", {}).get("name")}
            if response.status_code not in RETRYABLE_STATUS_CODES:
                return {}
            failure = f"status code {response.status_code}"
        except requests.exceptions.JSONDecodeError:
            return {}
        except requests.RequestException as error:
            failure = f"{type(error).__name__}: {error}"
        if attempt < RETRY_MAX_ATTEMPTS:
            backoff = RETRY_BACKOFF_SECONDS[min(attempt - 1, len(RETRY_BACKOFF_SECONDS) - 1)]
            time.sleep(backoff + random.uniform(0, RETRY_JITTER_SECONDS))  # nosec B311 - jitter timing only

    logger.info(
        f"Could not get the name of label {label_id} after {RETRY_MAX_ATTEMPTS} attempts ({failure}). "
        "Returning the events without it."
    )
    return {}


def get_sort_param(input_string: str) -> str:
    """
    Converts input_string to the sort parameters according to the API docs
    :param input_string: Input string that contains parameter name and sort order i.e. Created Time Ascending
    :return: Str ready to be added as a query parameter
    """
    if not input_string:
        return ""
    sort_directions = {"ascending": "ASC", "descending": "DESC"}
    splitted_input_string = input_string.lower().split(" ")
    direction = splitted_input_string.pop()
    output_string = "_".join(splitted_input_string)
    for key, value in sort_directions.items():
        if key == direction:
            output_string += f",{value}"
            break
    return output_string


def convert_list_to_string(list_of_params: List[str]) -> str:
    """
    Converts list of str parameters into str with those names separated by comma
    :param list_of_params: List of str containing parameters
    :return: str containing priority names separated by comma
    """
    if not list_of_params:
        return ""
    return ",".join(list_of_params)


class ResourceHelper(object):
    """
    Class for helper methods for making requests against the InsightAppSec API. A new instance should
    be instantiated within the action/trigger being developed. New methods should be
    created as instance methods to allow reference of the logger and session passed to
    the __init__ function during instantiation.
    """

    _ERRORS = {
        400: "Bad Request",
        401: "Unauthorized",
        404: "Not Found",
        500: "Internal Server Error",
        503: "Service Unavailable",
        000: "Unknown Status Code",
    }

    def __init__(self, connection_headers, logger):
        """
        Creates a new instance of ResourceHelper
        :param session: Session object available to Komand actions/triggers, usually self.connection.session
        :param logger: Logger object available to Komand actions/triggers, usually self.logger
        :return: ResourceHelper object
        """

        self.logger = logger
        self.headers = connection_headers  # keep the API key and other headers set from the connection level

        # extract the request ID from the request context
        self.logging_context = get_logging_context()

        # add the request ID to the headers or make a new one if we're running on an orchestrator
        self.headers["R7-Correlation-Id"] = self.logging_context.get("R7-Correlation-Id", str(uuid.uuid4()))

    @staticmethod
    def _is_retryable_request(method: str, endpoint: str) -> bool:
        """
        Decides whether a request is safe to retry on a transient 5xx.

        POST is the only method we guard: a create that commits server-side before
        returning a 5xx must never be duplicated by a retry. The one exception is
        read-only search POSTs (e.g. investigations/_search), which are the primary
        source of the transient indexing-lag 5xx and carry no write side effect. Every
        other method the plugin issues (GET, DELETE) is idempotent and safe to re-send.

        :param method: HTTP method for the request
        :param endpoint: The request URL (inspected for search endpoints)
        :return: True if the request may be retried
        """
        if method.upper() == "POST":
            return endpoint.endswith(RETRYABLE_POST_ENDPOINT_SUFFIXES)
        return True

    @staticmethod
    def _is_gateway_unauthorized(response: requests.Response) -> bool:
        """
        Tells the platform gateway's own 401 apart from a rejected key: the gateway answers 401 with
        GATEWAY_UNAUTHORIZED_MESSAGE for a valid key when it cannot look up the key's access, and the same request
        passes when it is sent again.

        :param response: The response to inspect
        :return: True if the response is that 401
        """
        return response.status_code == 401 and GATEWAY_UNAUTHORIZED_MESSAGE in response.text

    def _unauthorized_exception(self, response: requests.Response) -> PluginException:
        """
        Builds the exception for a 401 or 403. The gateway's own 401 is named as such, because calling it an
        invalid API key sends the user to check a key that is fine; every other 401 and 403 is a rejected key.

        :param response: The 401 or 403 response
        :return: The exception to raise
        """
        if self._is_gateway_unauthorized(response):
            return PluginException(
                cause=f'The platform gateway answered "{GATEWAY_UNAUTHORIZED_MESSAGE}".',
                assistance="This is usually temporary, so run the step again. "
                "If it keeps failing, check the API key of the connection.",
                data=response.text,
            )
        return PluginException(preset=PluginException.Preset.API_KEY, data=response.text)

    def _send_with_retry(self, request: requests.Request) -> requests.Response:
        """
        Sends a request, retrying on transient 5xx responses with backoff. A GET that meets the gateway's own 401
        (see `_is_gateway_unauthorized`) is sent once more first.

        A newly created record can take a short time to become searchable (~1-2s indexing
        lag), so a follow-up request can transiently return a 5xx. Retrying over a short
        window resolves the vast majority of these. Retries are
        restricted to requests that are safe to repeat (see `_is_retryable_request`) so
        non-idempotent writes are never duplicated. Non-5xx responses (including 4xx) are
        returned immediately and handled by the caller; the final 5xx response after all
        attempts is returned so the caller raises as before.

        :param request: The (unprepared) request to send
        :return: The requests.Response from the last attempt
        """
        correlation_id = self.headers.get("R7-Correlation-Id", "N/A")
        retryable = self._is_retryable_request(request.method, request.url)
        with requests.Session() as session:
            prepared_request = session.prepare_request(request)
            response = session.send(prepared_request, timeout=REQUEST_TIMEOUT_SECONDS)
            if request.method.upper() == "GET" and self._is_gateway_unauthorized(response):
                backoff = RETRY_BACKOFF_SECONDS[0]
                backoff += random.uniform(0, RETRY_JITTER_SECONDS)  # nosec B311 - jitter timing, not security-sensitive
                self.logger.info(
                    f"The platform gateway answered 401 (request ID: {correlation_id}). "
                    f"Retrying once in {backoff:.1f}s."
                )
                time.sleep(backoff)
                response = session.send(prepared_request, timeout=REQUEST_TIMEOUT_SECONDS)
            if not retryable:
                return response
            for attempt in range(1, RETRY_MAX_ATTEMPTS):
                if response.status_code not in RETRYABLE_STATUS_CODES:
                    return response
                backoff = RETRY_BACKOFF_SECONDS[min(attempt - 1, len(RETRY_BACKOFF_SECONDS) - 1)]
                backoff += random.uniform(0, RETRY_JITTER_SECONDS)  # nosec B311 - jitter timing, not security-sensitive
                self.logger.info(
                    f"InsightIDR returned a transient status code of {response.status_code} "
                    f"(request ID: {correlation_id}). Retrying in {backoff:.1f}s "
                    f"(attempt {attempt + 1} of {RETRY_MAX_ATTEMPTS})."
                )
                time.sleep(backoff)
                response = session.send(prepared_request, timeout=REQUEST_TIMEOUT_SECONDS)
        return response

    def resource_request(self, endpoint: str, method: str = "get", params: dict = None, payload: dict = None) -> dict:
        """
        Sends a request to API with the provided endpoint and optional method/payload
        :param endpoint: Endpoint for the API call defined in endpoints.py
        :param method: HTTP method for the API request
        :param params: URL parameters to append to the request
        :param payload: JSON body for the API request if required
        :return: Dict containing the JSON response body
        """
        try:
            self.logger.info(
                f"Making request to {endpoint} with request ID: {self.headers.get('R7-Correlation-Id', 'N/A')}",
            )
            _request = requests.Request(
                method=method.upper(), headers=self.headers, url=endpoint, params=params if params else {}
            )
            if payload:
                _request.json = payload

            response = self._send_with_retry(_request)

        except requests.RequestException as error:
            self.logger.error(error)
            raise
        if response.status_code in range(200, 299):
            resource = response.text
            return {"resource": resource, "status": response.status_code}
        else:
            try:
                error_response = response.json()
                message = error_response.get("message", DEFAULT_ERROR_MESSAGE)
                correlation_id = error_response.get("correlation_id")
            except json.decoder.JSONDecodeError:
                message, correlation_id = DEFAULT_ERROR_MESSAGE, "None"

            status_code_message = self._ERRORS.get(response.status_code, self._ERRORS[000])
            self.logger.error(f"The endpoint is {endpoint}")
            self.logger.error(
                f"{status_code_message} (Status Code: {response.status_code}, Correlation ID: {correlation_id}): {message}"
            )
            raise PluginException(f"InsightIDR returned a status code of {response.status_code}: {status_code_message}")

    def _handle_response_status(self, response: requests.Response) -> None:
        """
        Handles the response status code and raises appropriate exceptions
        :param response: Response object from the request
        :return: None
        """
        if response.status_code == 400:
            raise PluginException(preset=PluginException.Preset.BAD_REQUEST, data=response.text)
        if response.status_code in [401, 403]:
            raise PluginException(preset=PluginException.Preset.API_KEY, data=response.text)
        if response.status_code == 404:
            raise PluginException(preset=PluginException.Preset.NOT_FOUND, data=response.text)
        if 400 < response.status_code < 500:
            raise PluginException(preset=PluginException.Preset.UNKNOWN, data=response.text)
        if response.status_code >= 500:
            raise PluginException(preset=PluginException.Preset.SERVER_ERROR, data=response.text)

    def make_request(  # noqa: MC0001
        self, path: str, method: str = "GET", params: dict = None, json_data: dict = None, files: dict = None
    ):
        try:
            self.logger.info(
                f"Making request to {path} with request ID: {self.headers.get('R7-Correlation-Id', 'N/A')}",
            )
            _request = requests.Request(
                method=method.upper(),
                headers=self.headers,
                url=path,
                json=json_data,
                params=params,
                files=files,
            )

            response = self._send_with_retry(_request)
            if response.status_code == 400:
                raise PluginException(preset=PluginException.Preset.BAD_REQUEST, data=response.text)
            if response.status_code in [401, 403]:
                raise self._unauthorized_exception(response)
            if response.status_code == 404:
                raise PluginException(
                    cause="Resource not found.",
                    assistance="Verify your input is correct and not malformed and try again. If the issue persists, "
                    "please contact support.",
                    data=response.text,
                )
            if 400 < response.status_code < 500:
                raise PluginException(preset=PluginException.Preset.UNKNOWN, data=response.text)
            if response.status_code >= 500:
                raise PluginException(preset=PluginException.Preset.SERVER_ERROR, data=response.text)
            if response.status_code == 204:
                return response
            if 200 <= response.status_code < 300:
                if method == "GET" and "attachments/" in path and not path.endswith("/metadata"):
                    return response.content
                return clean(response.json())

            raise PluginException(preset=PluginException.Preset.UNKNOWN, data=response.text)
        except json.decoder.JSONDecodeError as error:
            raise PluginException(preset=PluginException.Preset.INVALID_JSON, data=error)
        except requests.exceptions.HTTPError as error:
            raise PluginException(preset=PluginException.Preset.UNKNOWN, data=error)

    def create_comment(self, endpoint: str, json_data: dict):
        self.headers["Accept-version"] = "comments-preview"
        return self.make_request(path=endpoint, method="POST", json_data=json_data)

    def delete_comment(self, endpoint: str):
        self.headers["Accept-version"] = "comments-preview"
        return self.make_request(path=endpoint, method="DELETE")

    def list_comments(self, endpoint: str, parameters: dict):
        self.headers["Accept-version"] = "comments-preview"
        return self.make_request(path=endpoint, params=parameters)

    def list_attachments(self, endpoint: str, parameters: dict):
        self.headers["Accept-version"] = "comments-preview"
        return self.make_request(path=endpoint, params=parameters)

    def delete_attachment(self, endpoint: str):
        self.headers["Accept-version"] = "comments-preview"
        return self.make_request(path=endpoint, method="DELETE")

    def download_attachment(self, endpoint: str):
        self.headers["Accept-version"] = "comments-preview"
        content = self.make_request(path=endpoint)
        return str(base64.b64encode(content), "utf-8")

    def upload_attachment(self, endpoint: str, files: dict):
        self.headers["Accept-version"] = "comments-preview"
        return self.make_request(path=endpoint, method="POST", files=files)

    def get_attachment_information(self, endpoint: str):
        self.headers["Accept-version"] = "comments-preview"
        return self.make_request(path=endpoint)

    @staticmethod
    def extract_and_fix_json_all_strings(text: str) -> Dict[str, Any]:
        # Extract JSON-like content (enclosed in curly braces)
        match = re.search(r"\{.*}", text, re.DOTALL)
        if not match:
            raise ValueError("No JSON-like fragment found in the input string")

        json_fragment = match.group()

        # Fix broken stringified arrays and unescaped control characters
        def fix_broken_string_arrays_and_control_chars(fragment: str) -> str:
            def replacer(match: re.Match) -> str:
                key = match.group(1)
                raw_value = match.group(2)

                # If it looks like a broken stringified array (["..."])
                if raw_value.startswith('["') and raw_value.endswith('"]'):
                    inner = raw_value[1:-1]
                    inner = inner.replace('"', '\\"')  # Escape inner quotes
                    inner = inner.replace("\n", "\\n").replace("\r", "\\r")  # Escape control characters
                    fixed_value = f'"{inner}"'
                    return f'"{key}":{fixed_value}'

                return match.group(0)  # Leave other values unchanged

            # Match fields where the value is a stringified array (possibly malformed)
            pattern = r'"([^"]+)"\s*:\s*"(\[.*?\])"'
            return re.sub(pattern, replacer, fragment, flags=re.DOTALL)

        fixed_json_str = fix_broken_string_arrays_and_control_chars(json_fragment)

        # Attempt to parse the corrected JSON string
        try:
            return json.loads(fixed_json_str)
        except json.decoder.JSONDecodeError:
            return json.loads(json.dumps(fixed_json_str))

    @staticmethod
    def get_log_entries_with_new_labels(connection: Connection, log_entries: [dict]) -> [dict]:  # noqa: C901
        label_ids = set()
        for log_entry in log_entries:
            for label in log_entry.get("labels", []):
                label_ids.add(label.get("id"))

        # Threads, not asyncio, because under gevent steps overlap on one thread and asyncio.run fails there
        with ThreadPoolExecutor() as executor:
            labels = list(
                executor.map(
                    lambda label_id: get_label_for_id(label_id, connection.url, connection.headers, connection.logger),
                    label_ids,
                )
            )

        labels_by_id = {}
        for label in labels:
            if label:
                labels_by_id[label.get("id")] = label.get("name")

        new_log_entries: [dict] = []
        for log_entry in log_entries:
            new_log_entry = dict(log_entry)
            new_log_entry["message"] = ResourceHelper.extract_and_fix_json_all_strings(log_entry.get("message", "{}"))

            entry_labels = []
            for label in log_entry.get("labels", []):
                label_id = label.get("id")
                if label_id and labels_by_id.get(label_id):
                    entry_labels.append(labels_by_id[label_id])
            new_log_entry["labels"] = entry_labels
            new_log_entries.append(new_log_entry)

        return new_log_entries
