import json
from urllib.parse import quote

import requests
from insightconnect_plugin_runtime.exceptions import PluginException

# Every tier of the endoflife.ai API accepts a batch of at least this many items,
# so chunking at this size works with a free key.
BATCH_CHUNK_SIZE = 5

# Fields copied from an API score object into a flat action output, in output order.
SCORE_FIELDS = (
    "product",
    "version",
    "status",
    "eol_date",
    "days_until_eol",
    "days_past_eol",
    "score",
    "band",
    "grade",
    "extended_support_available",
    "eol_date_source",
    "eol_date_confidence",
    "product_url",
)

# Extra fields kept on each row of the Get Product action.
VERSION_EXTRA_FIELDS = (
    "release_date",
    "latest_release",
    "extended_support_date",
    "score_card_url",
)


def path_segment(value, lowercase: bool = False) -> str:
    """
    URL-encode one path segment such as a product slug or version.

    A slash is encoded, so it stays inside the segment. "." and ".." are refused:
    encoding leaves dots as they are, and the HTTP client would fold a dot segment
    away and call a different route (".." as a product reads /v1/). An empty value
    is returned empty for the action to refuse with its own message.
    """
    text = str(value if value is not None else "").strip()
    if lowercase:
        text = text.lower()
    if text in (".", ".."):
        raise PluginException(
            cause=f'"{text}" is not a valid product or version.',
            assistance='Provide a product slug such as "nodejs" and a version such as "20".',
        )
    return quote(text, safe="")


def request_json(connection, method: str, path: str, json_body=None):
    """
    Call the endoflife.ai API and return (status_code, parsed JSON).

    Network failures, rate limits, server errors and any status other than 2xx
    or 404 raise PluginException, decided by the status code before the body is
    read, so a non-JSON error page (from a proxy, say) keeps its status code.
    A 404 is returned to the caller with its JSON body, which names the reason.
    """
    url = f"{connection.base}{path}"
    try:
        response = requests.request(method, url, headers=connection.headers, json=json_body, timeout=30)
    except requests.exceptions.Timeout as error:
        raise PluginException(preset=PluginException.Preset.TIMEOUT, data=str(error))
    except requests.exceptions.RequestException as error:
        raise PluginException(preset=PluginException.Preset.CONNECTION_ERROR, data=str(error))

    status_code = response.status_code
    if status_code == 401 or status_code == 403:
        raise PluginException(preset=PluginException.Preset.API_KEY, data=response.text)
    if status_code == 429:
        raise PluginException(preset=PluginException.Preset.RATE_LIMIT, data=response.text)
    if status_code >= 500:
        raise PluginException(preset=PluginException.Preset.SERVER_ERROR, data=response.text)
    if status_code != 404 and not 200 <= status_code < 300:
        raise PluginException(
            cause="Received an unexpected response from endoflife.ai.",
            assistance=f"Status code was {status_code}.",
            data=response.text,
        )

    try:
        json_ = response.json()
    except json.decoder.JSONDecodeError:
        if status_code == 404:
            raise PluginException(
                cause="Received an unexpected response from endoflife.ai.",
                assistance="Status code was 404 and the body was not JSON. Verify the URL in the connection.",
                data=response.text,
            )
        raise PluginException(preset=PluginException.Preset.INVALID_JSON, data=response.text)
    return status_code, json_


def error_message(json_) -> str:
    """
    The API's own explanation from an error body or a batch item that did not resolve.

    The same fields appear on a single-lookup 404 and on a batch item: "error", then
    "reason" (why a version was refused on purpose), "candidates" (the cycles of a
    version line split into several, or the models a name matches) and "did_you_mean"
    (the closest tracked slugs for an unknown product).
    """
    if not isinstance(json_, dict):
        return "Not found"
    message = str(json_.get("error") or "Not found")
    reason = json_.get("reason")
    if reason and str(reason) != message:
        message = f"{message}: {reason}"
    candidates = json_.get("candidates")
    if isinstance(candidates, list) and candidates:
        message = f"{message}. Candidates: {', '.join(str(c) for c in candidates)}"
    did_you_mean = json_.get("did_you_mean")
    if isinstance(did_you_mean, list) and did_you_mean:
        message = f"{message}. Did you mean: {', '.join(str(s) for s in did_you_mean)}"
    return message


def score_to_output(obj: dict, extra_fields=()) -> dict:
    """Flatten one API score object into the plugin's output fields."""
    out = {}
    for field in SCORE_FIELDS:
        out[field] = obj.get(field)
    for field in extra_fields:
        out[field] = obj.get(field)
    factors = obj.get("factors") or {}
    out["cisa_kev_exposure"] = factors.get("cisa_kev_exposure")
    return out
