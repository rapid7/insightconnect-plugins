import os
import sys
from unittest import TestCase
from unittest.mock import MagicMock, patch

import requests
from insightconnect_plugin_runtime.exceptions import PluginException

sys.path.append(os.path.abspath("../"))
sys.path.append(os.path.abspath("./"))

from icon_dectrax.actions.get_edl_feed import GetEdlFeed
from icon_dectrax.actions.get_edl_feed.schema import Output
from icon_dectrax.connection.connection import Connection


class TestGetEdlFeed(TestCase):
    def setUp(self):
        self.connection = Connection()
        self.connection.logger = MagicMock()
        self.connection.connect(
            {
                "url": "https://api.grid.dectrax.com",
                "api_key": {"secretKey": "test-key"},
                "ssl_verify": True,
            }
        )
        self.action = GetEdlFeed()
        self.action.connection = self.connection
        self.action.logger = MagicMock()

    @patch("requests.get")
    def test_get_edl_feed_success(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.text = "# Dectrax External Dynamic List (EDL)\n198.51.100.24\n203.0.113.88\n"
        mock_get.return_value = mock_response

        response = self.action.run({})
        self.assertTrue(response[Output.SUCCESS])
        self.assertIn("198.51.100.24", response[Output.FEED_CONTENT])
        mock_get.assert_called_once_with(
            "https://api.grid.dectrax.com/feeds/blocklist/critical.txt",
            params=None,
            headers=self.connection.headers,
            verify=True,
            timeout=15,
        )
        self.assertEqual(mock_get.call_args.kwargs["headers"].get("Authorization"), "Bearer test-key")

    @patch("requests.get")
    def test_get_edl_feed_non_200(self, mock_get):
        mock_response = MagicMock()
        mock_response.status_code = 401
        mock_response.text = "# Error: Invalid or revoked feed token"
        mock_get.return_value = mock_response

        with self.assertRaises(PluginException) as ctx:
            self.action.run({})
        self.assertEqual(ctx.exception.data, "# Error: Invalid or revoked feed token")

    @patch("requests.get")
    def test_get_edl_feed_request_exception(self, mock_get):
        mock_get.side_effect = requests.exceptions.ConnectionError("dns failure")

        with self.assertRaises(PluginException) as ctx:
            self.action.run({})
        self.assertIn("dns failure", ctx.exception.data)
