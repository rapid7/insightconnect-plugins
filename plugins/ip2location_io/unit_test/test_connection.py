import os
import sys

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import patch

from insightconnect_plugin_runtime.exceptions import ConnectionTestException

from icon_ip2location_io.actions.lookup_ip_address import LookupIpAddress
from util import Util


@patch("requests.get", side_effect=Util.mock_request)
class TestConnection(TestCase):
    def test_connection_with_key(self, mock_get):
        action = Util.default_connector(LookupIpAddress())
        self.assertEqual({"success": True}, action.connection.test())

    def test_connection_keyless(self, mock_get):
        action = Util.default_connector(LookupIpAddress(), api_key=None)
        self.assertEqual({"success": True}, action.connection.test())
        self.assertNotIn("Authorization", mock_get.call_args.kwargs["headers"])

    def test_connection_invalid_key(self, mock_get):
        action = Util.default_connector(LookupIpAddress(), api_key="BADKEY")
        with self.assertRaises(ConnectionTestException) as context:
            action.connection.test()
        self.assertEqual("Invalid API key.", context.exception.cause)
