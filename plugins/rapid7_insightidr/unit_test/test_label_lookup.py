import os
import sys

sys.path.append(os.path.abspath("../"))

import asyncio
from typing import Any
from unittest import TestCase
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
from komand_rapid7_insightidr.actions.advanced_query_on_log import AdvancedQueryOnLog
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL
from komand_rapid7_insightidr.util.constants import LABEL_REQUEST_TIMEOUT_SECONDS, RETRY_MAX_ATTEMPTS
from komand_rapid7_insightidr.util.resource_helper import ResourceHelper, _get_async_session
from parameterized import parameterized

from util import Util

GOOD_LABEL_ID = "00000000-0000-0000-0000-000000000006"
FLAKY_LABEL_ID = "00000000-0000-0000-0000-000000000007"
GOOD_LABEL_URL = f"{Util.STUB_URL_API}/log_search/management/labels/{GOOD_LABEL_ID}"
FLAKY_LABEL_URL = f"{Util.STUB_URL_API}/log_search/management/labels/{FLAKY_LABEL_ID}"
LOG_ENTRIES = [{"message": "{}", "labels": [{"id": GOOD_LABEL_ID}, {"id": FLAKY_LABEL_ID}]}]


class MockLabelResponse:
    def __init__(self, status: int, name: str = "", json_error: Exception | None = None) -> None:
        self.status = status
        self.name = name
        self.json_error = json_error

    async def json(self) -> dict[str, Any]:
        if self.json_error:
            raise self.json_error
        return {"label": {"name": self.name}}


def label_timeout() -> aiohttp.ConnectionTimeoutError:
    return aiohttp.ConnectionTimeoutError(f"Connection timeout to host {FLAKY_LABEL_URL}")


class TestLabelLookup(TestCase):
    def setUp(self) -> None:
        self.connection = Util.default_connector(AdvancedQueryOnLog()).connection
        self.mock_sleep = patch("asyncio.sleep", new_callable=AsyncMock).start()
        self.mock_get = patch("aiohttp.ClientSession.get", new_callable=AsyncMock).start()
        self.mock_log = patch.object(self.connection.logger, "info").start()
        self.addCleanup(patch.stopall)

    def set_flaky_label_replies(self, replies: list[Any]) -> None:
        good_label = MockLabelResponse(200, "Out of order entry")

        async def get(url: str, *args: Any, **kwargs: Any) -> MockLabelResponse:
            if url == GOOD_LABEL_URL:
                return good_label
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        self.mock_get.side_effect = get

    def flaky_label_calls(self) -> int:
        return len([call for call in self.mock_get.call_args_list if call.args[0] == FLAKY_LABEL_URL])

    @parameterized.expand(
        [
            # A timeout on the first lookup is retried and the label is resolved
            (
                "timeout_then_success",
                [label_timeout(), MockLabelResponse(200, "Out of events")],
                ["Out of order entry", "Out of events"],
                2,
                0,
            ),
            # A transient server error is retried and the label is resolved
            (
                "server_error_then_success",
                [MockLabelResponse(503), MockLabelResponse(200, "Out of events")],
                ["Out of order entry", "Out of events"],
                2,
                0,
            ),
            # A lookup that times out every attempt drops only that label, the event is still returned
            (
                "timeout_every_attempt",
                [label_timeout() for _ in range(RETRY_MAX_ATTEMPTS)],
                ["Out of order entry"],
                RETRY_MAX_ATTEMPTS,
                1,
            ),
            # A missing label is not retried
            ("not_found", [MockLabelResponse(404)], ["Out of order entry"], 1, 0),
            # A reply that is not JSON fails the same way every time so it is not retried
            (
                "not_json",
                [MockLabelResponse(200, json_error=aiohttp.ContentTypeError(MagicMock(), ()))],
                ["Out of order entry"],
                1,
                0,
            ),
        ]
    )
    def test_label_lookup(
        self,
        _name: str,
        replies: list[Any],
        expected_labels: list[str],
        expected_calls: int,
        expected_logs: int,
    ) -> None:
        self.set_flaky_label_replies(replies)

        result = ResourceHelper.get_log_entries_with_new_labels(self.connection, LOG_ENTRIES)

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].get("labels"), expected_labels)
        self.assertEqual(self.flaky_label_calls(), expected_calls)

        # Each retry waits for the backoff and only a lookup that runs out of attempts is logged
        self.assertEqual(self.mock_sleep.await_count, expected_calls - 1)
        self.assertEqual(self.mock_log.call_count, expected_logs)

    def test_session_has_request_timeout(self) -> None:
        # Without an explicit timeout aiohttp waits up to 300 seconds, longer than a cloud step may run
        async def session_timeout() -> aiohttp.ClientTimeout:
            async with _get_async_session({}) as session:
                return session.timeout

        self.assertEqual(asyncio.run(session_timeout()).total, LABEL_REQUEST_TIMEOUT_SECONDS)

    def test_failure_log_has_no_api_key(self) -> None:
        # The repr of an aiohttp response error carries the request headers, including the API key
        api_key = self.connection.headers.get("X-Api-Key")
        request_info = aiohttp.RequestInfo(
            URL(FLAKY_LABEL_URL), "GET", CIMultiDictProxy(CIMultiDict({"X-Api-Key": api_key})), URL(FLAKY_LABEL_URL)
        )
        self.set_flaky_label_replies([aiohttp.TooManyRedirects(request_info, ()) for _ in range(RETRY_MAX_ATTEMPTS)])

        ResourceHelper.get_log_entries_with_new_labels(self.connection, LOG_ENTRIES)

        logged = self.mock_log.call_args.args[0]
        self.assertIn("TooManyRedirects", logged)
        self.assertNotIn(api_key, logged)
