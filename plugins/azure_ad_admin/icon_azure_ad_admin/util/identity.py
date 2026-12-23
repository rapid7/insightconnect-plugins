from urllib.parse import quote, unquote

from insightconnect_plugin_runtime.exceptions import PluginException


def encode_user_identifier(user_id: str) -> str:
    """
    Make a user identifier (Object ID, UPN or guest UPN) safe to use as a single Graph URL path segment.

    Raw guest UPNs (``jane_subsidiary.com#EXT#@company.onmicrosoft.com``) are percent-encoded so ``#`` is not
    treated as a URL fragment. Identifiers that are already percent-encoded (``%23EXT%23``) are decoded exactly
    once before encoding, so they are never double encoded. User principal names cannot contain ``%``.
    """
    value = unquote(user_id.strip())
    if value in ("", ".", ".."):
        raise PluginException(
            cause="User ID is not valid.",
            assistance="Provide a user Object ID or user principal name.",
        )
    return quote(value, safe="@")
