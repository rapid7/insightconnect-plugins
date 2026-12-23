import os
import sys

sys.path.append(os.path.abspath("../"))

from typing import Any, Dict
from unittest import TestCase
from unittest.mock import MagicMock, patch

from icon_servicenow.actions.create_change_request.action import CreateChangeRequest
from icon_servicenow.actions.create_change_request.schema import CreateChangeRequestOutput, Input
from insightconnect_plugin_runtime.exceptions import PluginException
from jsonschema import validate
from parameterized import parameterized

from util import Util


class TestCreateChangeRequest(TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.action = Util.default_connector(CreateChangeRequest())

    @parameterized.expand([({},), ({"short_description": "ExampleTest"})])
    @patch("requests.post", side_effect=Util.mocked_requests)
    def test_create_change_request(self, additional_fields: Dict[str, Any], mock_post: MagicMock) -> None:
        actual = self.action.run({Input.ADDITIONAL_FIELDS: additional_fields})
        expected = {"success": True}
        validate(actual, CreateChangeRequestOutput.schema)
        self.assertEqual(actual, expected)

    @patch("requests.post")
    def test_create_change_request_without_result(self, mock_post: MagicMock) -> None:
        # A response that holds no change request means none was created
        empty_result = MagicMock(
            status_code=200,
            headers={"Content-Type": "application/json"},
            content=b'{"result": {}}',
            json=MagicMock(return_value={"result": {}}),
        )
        mock_post.side_effect = lambda *args, **kwargs: (
            empty_result if kwargs.get("url").endswith("/change") else Util.mocked_requests(*args, **kwargs)
        )
        with self.assertRaises(PluginException) as error:
            self.action.run({Input.ADDITIONAL_FIELDS: {}})
        self.assertEqual(error.exception.cause, "Error: Create Change Request failed - no change request returned.")
