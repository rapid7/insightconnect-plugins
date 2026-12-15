import json
import logging
import os
from unittest import TestCase, mock

from greynoise.exceptions import RateLimitError, RequestFailure
from icon_greynoise.actions.callback_ip_lookup import CallbackIpLookup
from insightconnect_plugin_runtime.exceptions import PluginException

from util import MockConnection, read_file_to_string


def callback_response(*_args, **_kwargs):
    return json.loads(read_file_to_string(os.path.join(os.path.dirname(__file__), "payloads/callback_ip.json")))


class TestCallbackIpLookup(TestCase):
    @mock.patch("greynoise.GreyNoise.callback_ip", side_effect=callback_response)
    def test_callback_ip_lookup(self, mock_get):
        log = logging.getLogger("Test")
        action = CallbackIpLookup()
        action.connection = MockConnection()
        action.logger = log

        results = action.run({"ip_address": "1.2.3.4", "source_workspace": "GreyNoise"})

        self.assertEqual(callback_response(), results)
        self.assertNotIn("message", results)
        self.assertEqual(mock_get.call_args.args[0], "1.2.3.4")
        self.assertEqual(mock_get.call_args.kwargs["source_workspace"], "GreyNoise")

    @mock.patch(
        "greynoise.GreyNoise.callback_ip",
        return_value={"ip": "198.51.100.42", "active_files": None},
    )
    def test_callback_ip_lookup_omits_null_arrays(self, _mock_get):
        action = CallbackIpLookup()
        action.connection = MockConnection()
        action.logger = logging.getLogger("Test")

        results = action.run({"ip_address": "1.2.3.4"})

        self.assertEqual({"ip": "198.51.100.42"}, results)

    def _action(self):
        action = CallbackIpLookup()
        action.connection = MockConnection()
        action.logger = logging.getLogger("Test")
        return action

    @mock.patch(
        "greynoise.GreyNoise.callback_ip",
        side_effect=RateLimitError("too many requests"),
    )
    def test_callback_ip_lookup_rate_limit(self, _mock_get):
        with self.assertRaises(PluginException) as context:
            self._action().run({"ip_address": "1.2.3.4"})

        self.assertEqual("GreyNoise API rate limit exceeded.", context.exception.cause)
        self.assertEqual("Wait and try again.", context.exception.assistance)
        self.assertEqual(str(RateLimitError("too many requests")), context.exception.data)

    @mock.patch(
        "greynoise.GreyNoise.callback_ip",
        side_effect=RequestFailure(500, "server error"),
    )
    def test_callback_ip_lookup_request_failure(self, _mock_get):
        with self.assertRaises(PluginException) as context:
            self._action().run({"ip_address": "1.2.3.4"})

        self.assertEqual("API responded with ERROR: 500 - server error.", context.exception.cause)
        self.assertEqual("Please check error and try again.", context.exception.assistance)

    @mock.patch("greynoise.GreyNoise.callback_ip", side_effect=ValueError("Invalid IP address"))
    def test_callback_ip_lookup_sdk_value_error(self, _mock_get):
        with self.assertRaises(PluginException) as context:
            self._action().run({"ip_address": "1.2.3.4"})

        self.assertEqual(
            "Input does not appear to be valid: 1.2.3.4. Error Message: Invalid IP address",
            context.exception.cause,
        )
        self.assertEqual("Please provide a valid public IPv4 address.", context.exception.assistance)

    @mock.patch("greynoise.GreyNoise.callback_ip", side_effect=callback_response)
    def test_callback_ip_lookup_invalid_ip_is_rejected_before_the_call(self, mock_get):
        for ip_address in ("not-an-ip", "2001:db8::1"):
            with self.subTest(ip_address=ip_address):
                with self.assertRaises(PluginException) as context:
                    self._action().run({"ip_address": ip_address})

                self.assertTrue(context.exception.cause.startswith(f"Input does not appear to be valid: {ip_address}."))
                self.assertEqual("Please provide a valid public IPv4 address.", context.exception.assistance)
        mock_get.assert_not_called()
