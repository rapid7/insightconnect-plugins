import os
import sys
from base64 import b64encode

sys.path.append(os.path.abspath("../"))

from unittest import TestCase
from unittest.mock import Mock, patch

from insightconnect_plugin_runtime.exceptions import PluginException
from jsonschema.validators import validate
from komand_samanage.actions.attach_incident import AttachIncident
from parameterized import parameterized
from requests import HTTPError
from util import Util, mock_request_200

ATTACHMENT_CONTENT = b"hello"


class TestAttachIncident(TestCase):
    def setUp(self) -> None:
        self.action = Util.default_connector(AttachIncident())

    @parameterized.expand(
        [
            # Ordinary file name
            ("plain_name", "Example attachment name"),
            # File name with a directory
            ("name_with_directory", "reports/summary.txt"),
        ]
    )
    @patch("komand_samanage.util.api.request", side_effect=mock_request_200)
    def test_attach_incident(self, _name: str, attachment_name: str, mock_request: Mock) -> None:
        result = self.action.run(
            {
                "incident_id": 2134,
                "attachment_bytes": b64encode(ATTACHMENT_CONTENT).decode(),
                "attachment_name": attachment_name,
            }
        )
        validate(result, self.action.output.schema)
        self.assertEqual(result.get("attachment", {}).get("filename"), "Hello.txt")
        self.assertEqual(result.get("attachment", {}).get("attachable_id"), 31851783)

        # The name is only the file name of the upload and the content is sent from memory
        mock_request.assert_called_once()
        args, kwargs = mock_request.call_args
        self.assertEqual(args, ("POST", "https://api.samanage.com/attachments.json"))
        self.assertEqual(kwargs.get("data"), {"file[attachable_type]": "Incident", "file[attachable_id]": 2134})
        self.assertEqual(kwargs.get("files"), {"file[attachment]": (attachment_name, ATTACHMENT_CONTENT)})
        self.assertTrue(kwargs.get("verify"))

    @patch("komand_samanage.util.api.request")
    def test_attach_incident_error(self, mock_request: Mock) -> None:
        # Return the same error response for each call
        mock_request.return_value = Mock(status_code=500, content=b"error")
        mock_request.return_value.raise_for_status.side_effect = HTTPError()

        # This should fail with a PluginException
        with self.assertRaises(PluginException) as context:
            self.action.run(
                {
                    "incident_id": 2134,
                    "attachment_bytes": b64encode(ATTACHMENT_CONTENT).decode(),
                    "attachment_name": "a",
                }
            )

        # Verify the exception data
        self.assertEqual(context.exception.cause, "API returned an error: 500 b'error'")

    @patch("komand_samanage.util.api.request")
    def test_attach_incident_invalid_base64(self, mock_request: Mock) -> None:
        # This should fail with a PluginException
        with self.assertRaises(PluginException) as context:
            self.action.run({"incident_id": 2134, "attachment_bytes": "abc", "attachment_name": "a"})

        # Verify the exception data and that nothing was uploaded
        self.assertEqual(context.exception.cause, "The attachment bytes are not valid base64.")
        mock_request.assert_not_called()
