import os
import sys

sys.path.append(os.path.abspath("../"))

import logging
from unittest import TestCase
from unittest.mock import patch

import requests
from insightconnect_plugin_runtime.exceptions import PluginException
from komand_rapid7_insightidr.util.constants import REQUEST_TIMEOUT_SECONDS, RETRY_MAX_ATTEMPTS
from komand_rapid7_insightidr.util.resource_helper import ResourceHelper


def _make_response(status_code: int, body: str = "{}") -> requests.Response:
    response = requests.Response()
    response.status_code = status_code
    response._content = body.encode("utf-8")
    return response


class TestResourceHelperRetry(TestCase):
    def setUp(self) -> None:
        self.helper = ResourceHelper({}, logging.getLogger("test"))
        self.endpoint = "https://us.api.insight.rapid7.com/idr/v2/investigations/_search"

        self.mock_sleep = patch("time.sleep", return_value=None).start()
        self.mock_send = patch("requests.Session.send").start()
        self.addCleanup(patch.stopall)

    def test_resource_request_retries_5xx_then_succeeds(self) -> None:
        self.mock_send.side_effect = [_make_response(500), _make_response(200, '{"data": "ok"}')]

        result = self.helper.resource_request(self.endpoint, method="post")

        self.assertEqual(result["status"], 200)
        self.assertEqual(self.mock_send.call_count, 2)
        self.mock_sleep.assert_called_once()

    def test_resource_request_persistent_5xx_raises_after_max_attempts(self) -> None:
        self.mock_send.return_value = _make_response(500, '{"message": "boom"}')

        with self.assertRaises(PluginException):
            self.helper.resource_request(self.endpoint, method="post")

        self.assertEqual(self.mock_send.call_count, RETRY_MAX_ATTEMPTS)
        self.assertEqual(self.mock_sleep.call_count, RETRY_MAX_ATTEMPTS - 1)

    def test_resource_request_sends_with_timeout(self) -> None:
        # Both the initial attempt and the retry must carry the timeout
        self.mock_send.side_effect = [_make_response(500), _make_response(200, '{"data": "ok"}')]
        self.helper.resource_request(self.endpoint, method="post")

        # Initial attempt and the retry must both have a timeout, otherwise a stalled server hangs the caller
        self.assertEqual(self.mock_send.call_count, 2)
        for call in self.mock_send.call_args_list:
            self.assertEqual(call.kwargs["timeout"], REQUEST_TIMEOUT_SECONDS)

    def test_resource_request_timeout_propagates(self) -> None:
        # A timeout should not be retried, but should propagate immediately
        self.mock_send.side_effect = requests.Timeout("Read timed out")

        # The timeout exception should propagate without any retries
        with self.assertRaises(requests.Timeout):
            self.helper.resource_request(self.endpoint, method="post")
        self.assertEqual(self.mock_send.call_count, 1)

    def test_resource_request_4xx_not_retried(self) -> None:
        self.mock_send.return_value = _make_response(404, '{"message": "nope"}')

        with self.assertRaises(PluginException):
            self.helper.resource_request(self.endpoint, method="get")

        self.assertEqual(self.mock_send.call_count, 1)
        self.mock_sleep.assert_not_called()

    def test_make_request_retries_5xx_then_succeeds(self) -> None:
        self.mock_send.side_effect = [_make_response(503), _make_response(200, '{"data": "ok"}')]

        result = self.helper.make_request(self.endpoint, method="POST")

        self.assertEqual(result, {"data": "ok"})
        self.assertEqual(self.mock_send.call_count, 2)
        self.mock_sleep.assert_called_once()

    def test_make_request_persistent_5xx_raises_after_max_attempts(self) -> None:
        self.mock_send.return_value = _make_response(502, "gateway error")

        with self.assertRaises(PluginException):
            self.helper.make_request(self.endpoint, method="POST")

        self.assertEqual(self.mock_send.call_count, RETRY_MAX_ATTEMPTS)
        self.assertEqual(self.mock_sleep.call_count, RETRY_MAX_ATTEMPTS - 1)

    def test_make_request_4xx_not_retried(self) -> None:
        self.mock_send.return_value = _make_response(400, "bad request")

        with self.assertRaises(PluginException):
            self.helper.make_request(self.endpoint, method="POST")

        self.assertEqual(self.mock_send.call_count, 1)
        self.mock_sleep.assert_not_called()

    def test_non_idempotent_post_5xx_not_retried(self) -> None:
        # A create POST (not a search) must not be retried on 5xx to avoid duplicate writes.
        create_endpoint = "https://us.api.insight.rapid7.com/idr/v2/investigations"
        self.mock_send.return_value = _make_response(500, '{"message": "boom"}')

        with self.assertRaises(PluginException):
            self.helper.make_request(create_endpoint, method="POST")

        self.assertEqual(self.mock_send.call_count, 1)
        self.mock_sleep.assert_not_called()


GATEWAY_401_BODY = '{"message": "Could not authenticate user/session"}'
GATEWAY_401_CAUSE = 'The platform gateway answered "Could not authenticate user/session".'
GATEWAY_401_ASSISTANCE = (
    "This is usually temporary, so run the step again. If it keeps failing, check the API key of the connection."
)


class TestResourceHelperGatewayUnauthorized(TestCase):
    def setUp(self) -> None:
        self.helper = ResourceHelper({}, logging.getLogger("test"))
        self.get_endpoint = "https://us.api.insight.rapid7.com/idr/at/alerts/rrn:example/actors"
        self.post_endpoint = "https://us.api.insight.rapid7.com/idr/v2/investigations"

        self.mock_sleep = patch("time.sleep", return_value=None).start()
        self.mock_send = patch("requests.Session.send").start()
        self.addCleanup(patch.stopall)

    def test_get_retries_a_gateway_401_once_and_returns_the_result(self) -> None:
        self.mock_send.side_effect = [_make_response(401, GATEWAY_401_BODY), _make_response(200, '{"actors": []}')]

        result = self.helper.make_request(self.get_endpoint, method="GET")

        self.assertEqual(result, {"actors": []})
        self.assertEqual(self.mock_send.call_count, 2)
        self.mock_sleep.assert_called_once()
        for call in self.mock_send.call_args_list:
            self.assertEqual(call.kwargs["timeout"], REQUEST_TIMEOUT_SECONDS)

    def test_get_fails_naming_the_gateway_after_a_second_gateway_401(self) -> None:
        self.mock_send.return_value = _make_response(401, GATEWAY_401_BODY)

        with self.assertRaises(PluginException) as context:
            self.helper.make_request(self.get_endpoint, method="GET")

        self.assertEqual(self.mock_send.call_count, 2)
        self.assertEqual(context.exception.cause, GATEWAY_401_CAUSE)
        self.assertEqual(context.exception.assistance, GATEWAY_401_ASSISTANCE)
        self.assertEqual(context.exception.data, GATEWAY_401_BODY)

    def test_other_401_and_403_answers_read_as_before_and_are_not_retried(self) -> None:
        api_key_error = PluginException(preset=PluginException.Preset.API_KEY)
        answers = (
            (401, '{"message": "Unauthorized"}'),
            (401, '{"message": "Could not check user/session"}'),
            (403, '{"message": "Forbidden"}'),
            (403, GATEWAY_401_BODY),
        )
        for status_code, body in answers:
            with self.subTest(status_code=status_code, body=body):
                self.mock_send.reset_mock()
                self.mock_sleep.reset_mock()
                self.mock_send.return_value = _make_response(status_code, body)

                with self.assertRaises(PluginException) as context:
                    self.helper.make_request(self.get_endpoint, method="GET")

                self.assertEqual(self.mock_send.call_count, 1)
                self.mock_sleep.assert_not_called()
                self.assertEqual(context.exception.cause, api_key_error.cause)
                self.assertEqual(context.exception.assistance, api_key_error.assistance)
                self.assertEqual(context.exception.data, body)

    def test_post_is_not_retried_on_a_gateway_401(self) -> None:
        self.mock_send.return_value = _make_response(401, GATEWAY_401_BODY)

        with self.assertRaises(PluginException):
            self.helper.make_request(self.post_endpoint, method="POST")

        self.assertEqual(self.mock_send.call_count, 1)
        self.mock_sleep.assert_not_called()

    def test_resource_request_get_retries_a_gateway_401_once(self) -> None:
        self.mock_send.side_effect = [_make_response(401, GATEWAY_401_BODY), _make_response(200, '{"data": "ok"}')]

        result = self.helper.resource_request(self.get_endpoint, method="get")

        self.assertEqual(result["status"], 200)
        self.assertEqual(self.mock_send.call_count, 2)
