import logging
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import List, Union
from unittest import TestCase, mock

from icon_azure_sentinel.connection import Connection
from icon_azure_sentinel.triggers import GetNewIncidents
from icon_azure_sentinel.triggers.get_new_incidents.schema import Output
from icon_azure_sentinel.util.api import AzureSentinelClient
from parameterized import parameterized

sys.path.append(str(Path("../").absolute()))

# What the API returns for a filter without an owner clause
INCIDENTS = [
    {"name": "1", "properties": {"owner": {"assignedTo": "ICON O'Brien"}}},
    {"name": "2", "properties": {"owner": {"assignedTo": "Smith"}}},
    {"name": "3", "properties": {}},
]


class StopTrigger(Exception):
    pass


class TestGetNewIncidents(TestCase):
    def setUp(self) -> None:
        self.trigger = GetNewIncidents()
        self.trigger.connection = Connection()
        self.trigger.connection.api_client = mock.create_autospec(AzureSentinelClient)
        self.trigger.connection.api_client.list_incident.return_value = (INCIDENTS, 1)
        self.trigger.logger = logging.getLogger("trigger logger")
        self.trigger.send = mock.Mock()
        cache_dir = TemporaryDirectory()
        self.addCleanup(cache_dir.cleanup)
        self.trigger.cache_path = Path(cache_dir.name) / "cache.json"

    @parameterized.expand(
        [
            ("name with a quote is matched locally", "ICON O'Brien", False, ["1"]),
            ("name with a quote in another case", "icon o'brien", False, None),
            ("plain name is left to the API", "Smith", True, ["1", "2", "3"]),
        ]
    )
    @mock.patch("icon_azure_sentinel.triggers.get_new_incidents.trigger.time.sleep", side_effect=StopTrigger)
    def test_assigned_to(
        self,
        _name: str,
        assigned_to: str,
        owner_in_api_filter: bool,
        expected_names: Union[List[str], None],
        _sleep: mock.Mock,
    ) -> None:
        params = {
            "subscriptionId": "abcde",
            "resourceGroupName": "integrationLab",
            "workspaceName": "sentinel",
            "interval": 60,
            "status": "New",
            "assigned_to": assigned_to,
        }
        with self.assertRaises(StopTrigger):
            self.trigger.run(params)

        self.trigger.connection.api_client.list_incident.assert_called_once()
        api_filter = self.trigger.connection.api_client.list_incident.call_args.args[2]["filter"]
        self.assertEqual("properties/owner/assignedTo" in api_filter, owner_in_api_filter)
        if expected_names is None:
            self.trigger.send.assert_not_called()
            return
        self.trigger.send.assert_called_once()
        sent = self.trigger.send.call_args.args[0][Output.INCIDENTS]
        self.assertEqual([incident["name"] for incident in sent], expected_names)
