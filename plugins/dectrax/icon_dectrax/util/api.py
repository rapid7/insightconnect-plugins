import requests
from insightconnect_plugin_runtime.exceptions import PluginException


def request_get(
    url: str,
    headers: dict,
    verify: bool = True,
    params: dict = None,
    timeout: int = 15,
    network_error_cause: str = "Error connecting to DECTRAX API",
    network_error_assistance: str = "Verify the Server URL and network connectivity.",
    status_error_assistance: str = "Please verify the Server URL, API Key, and endpoint path.",
    expect_json: bool = True,
):
    """Execute a GET request against the DECTRAX API and normalize error handling."""
    try:
        response = requests.get(
            url,
            params=params,
            headers=headers,
            verify=verify,
            timeout=timeout,
        )
    except requests.exceptions.RequestException as err:
        raise PluginException(
            cause=f"{network_error_cause}: {err}",
            assistance=network_error_assistance,
            data=str(err),
        ) from err

    if response.status_code != 200:
        raise PluginException(
            cause=f"DECTRAX API returned unexpected status code {response.status_code}.",
            assistance=status_error_assistance,
            data=response.text,
        )

    if not expect_json:
        return response

    try:
        return response.json(), response
    except ValueError as err:
        raise PluginException(
            cause=f"DECTRAX API returned invalid JSON (HTTP {response.status_code}).",
            assistance="Verify that the Server URL points to a valid DECTRAX API gateway.",
            data=response.text,
        ) from err
