import os
import sys
import tempfile
from pathlib import Path
from typing import Optional

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import Mock, patch

from insightconnect_plugin_runtime.exceptions import PluginException
from komand_samanage.triggers.new_incidents import NewIncidents
from komand_samanage.triggers.new_incidents.schema import Input
from parameterized import parameterized
from util import Util, mock_request_200

CACHE_FILE_NAME = "cached_incidents_ids"
INCIDENT = {
    "id": 10000,
    "number": "1000",
    "name": "Incident Example Name",
    "description": "Example incident description",
    "state": "New",
    "site": {"id": 1, "name": "Austin TX, USA", "location": "AUS"},
}


class TestNewIncidents(TestCase):
    def setUp(self) -> None:
        self.trigger = Util.default_connector(NewIncidents())
        cache_dir = tempfile.TemporaryDirectory()
        self.addCleanup(cache_dir.cleanup)
        self.cache_dir = cache_dir.name
        self.cache_file = Path(self.cache_dir) / CACHE_FILE_NAME

    @parameterized.expand(
        [
            # Incident was not seen before and the cache holds another one
            ("new_incident", "20000\n", True, "20000\n10000\n"),
            # Incident is already in the cache
            ("cached_incident", "10000\n", False, "10000\n"),
            # Nothing was cached yet
            ("no_cache_file", None, True, "10000\n"),
        ]
    )
    @patch("komand_samanage.triggers.new_incidents.trigger.time.sleep", side_effect=Exception("stop polling"))
    @patch("insightconnect_plugin_runtime.Trigger.send")
    @patch("komand_samanage.util.api.request", side_effect=mock_request_200)
    def test_new_incidents(
        self,
        _name: str,
        cache_content: Optional[str],
        expect_sent: bool,
        expected_cache: str,
        mock_request: Mock,
        mock_send: Mock,
        mock_sleep: Mock,
    ) -> None:
        if cache_content is not None:
            self.cache_file.write_text(cache_content)

        # The sleep after the first poll is patched to raise so that the loop ends
        with patch("komand_samanage.triggers.new_incidents.trigger.CACHE_DIR", self.cache_dir):
            with self.assertRaises(PluginException):
                self.trigger.run({Input.FREQUENCY: 10})

        # The cache is kept in the cache directory and holds every incident that was sent
        self.assertEqual(self.cache_file.read_text(), expected_cache)
        if expect_sent:
            mock_send.assert_called_once_with({"incident": INCIDENT})
        else:
            mock_send.assert_not_called()
