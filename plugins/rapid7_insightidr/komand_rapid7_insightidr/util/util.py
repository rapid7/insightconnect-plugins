import logging
import os
import time
import requests
from flask import request
from insightconnect_plugin_runtime.exceptions import PluginException
from insightconnect_plugin_runtime.helper import clean_dict
from komand_rapid7_insightidr.util.constants import MAX_QUERY_RESUBMITS, STALLED_QUERY_SECONDS
from typing import Any, Callable, Tuple


def get_logging_context():
    log_values = {}
    # For cloud get our request ID from upstream services
    if os.environ.get("PLUGIN_RUNTIME_ENVIRONMENT", "") == "cloud":
        log_values["R7-Correlation-Id"] = request.headers.get("X-REQUEST-ID")
    return clean_dict(log_values)


def send_session_request(
    request_url: str, request_headers: dict[str, Any], request_id: str, request_params: dict[str, Any] = None
):
    if request_params is None:
        request_params = {}
    with requests.Session() as session:
        prepared_request = session.prepare_request(
            request=requests.Request(
                method="GET",
                headers={**request_headers, "R7-Correlation-Id": request_id},
                url=request_url,
                params=request_params,
            )
        )
        response = session.send(prepared_request)
    return response


def get_results_from_callback(  # noqa: MC0001
    connection: Any,
    logger: logging.Logger,
    callback_url: str,
    timeout: int,
    statistical: bool,
    request_id: str,
    resubmit: Callable[[], Tuple[str, object]],
) -> list[Any] | dict[str, Any]:
    """
    Get log entries from a callback URL.

    :param connection: The plugin connection, used for the request headers.
    :param logger: The calling action's logger.
    :param callback_url: str - The URL to fetch logs from.
    :param timeout: int - How long to wait for results before timing out.
    :param statistical: bool - Whether to fetch statistical results or event logs.
    :param request_id: str - The request ID for logging context.
    :param resubmit: Callable - Submits the query again and returns (callback url, log entries) like the actions'
        maybe_get_log_entries. Used when the query's progress stops changing.
    :return: list of log entries or statistical data.
    """
    logger.info(f"Trying to get results from callback URL: {callback_url}")
    counter = timeout
    resubmits = 0

    while callback_url and counter > 0:
        response = send_session_request(
            request_url=callback_url, request_headers=connection.headers, request_id=request_id
        )
        logger.info(f"IDR Response Status Code: {response.status_code}")

        try:
            # IDR seems to return both `raise_for_status` and `status_code` - value is in `status_code` / `raise_for_status` just returns `None`
            response.raise_for_status()
        except Exception as error:
            logger.error(f"Failed to get logs from InsightIDR: {error}")
            raise PluginException(
                cause="Failed to get logs from InsightIDR",
                assistance=f"Could not get logs from: {callback_url}",
                data=response.text,
            )

        results_object = response.json()

        if "progress" in results_object:
            progress = results_object.get("progress")
            logger.info(f"Progress: {progress}")
            polls_without_progress = 0
            while "progress" in results_object and counter > 0:
                time.sleep(1)
                counter -= 1
                logger.info("Results were not ready. Sleeping 1 second and trying again.")
                logger.info(f"Time left: {counter} seconds")
                response = send_session_request(
                    request_url=callback_url, request_headers=connection.headers, request_id=request_id
                )
                try:
                    response.raise_for_status()
                    results_object = response.json()
                    if "progress" in results_object:
                        logger.info(f"Updated Progress: {results_object.get('progress')}")
                except Exception as error:
                    logger.error(f"Failed to get logs during progress check: {error}")
                    raise PluginException(
                        cause="Failed to get logs during progress check",
                        assistance=f"Could not get logs from: {callback_url}",
                        data=response.text,
                    )

                new_progress = results_object.get("progress")
                polls_without_progress = polls_without_progress + 1 if new_progress == progress else 0
                progress = new_progress
                # A query can stop making progress on the Log Search side while a fresh copy of it returns in
                # seconds, so resubmit a stalled query while the timeout allows
                if (
                    "progress" in results_object
                    and polls_without_progress >= STALLED_QUERY_SECONDS
                    and resubmits < MAX_QUERY_RESUBMITS
                    and counter > 0
                ):
                    resubmits += 1
                    logger.info(
                        f"Query progress stuck at {progress} for {STALLED_QUERY_SECONDS} seconds. "
                        f"Resubmitting it ({resubmits} of {MAX_QUERY_RESUBMITS}) with {counter} seconds left."
                    )
                    callback_url, log_entries = resubmit()
                    if log_entries or not callback_url:
                        return log_entries
                    polls_without_progress = 0

        if statistical:
            log_entries = results_object
        else:
            log_entries = results_object.get("events", [])

        # Check for the next link before deciding to return or continue
        # note: It seems even successful, completed results contain next link, so check for progress first
        next_link = next((link for link in results_object.get("links", []) if link.get("rel") == "Next"), None)

        if "progress" not in results_object:
            logger.info("No more results to process. Exiting.")
            return log_entries
        elif next_link:
            logger.info(
                "Over 500 results are available for this query, but only a limited number will be returned. Please use a more specific query to get all results."
            )
            callback_url = next_link.get("href")

        counter -= 1
        if counter <= 0:
            logger.error("Timeout exceeded while waiting for logs.")
            raise PluginException(
                cause="Time out exceeded",
                assistance="Time out for the query results was exceeded. Try simplifying your query or extending the timeout period.",
            )

    logger.info("No valid log entries were fetched within the timeout period.")
    return {}
