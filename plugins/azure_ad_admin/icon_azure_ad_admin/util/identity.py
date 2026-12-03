import re
from urllib.parse import quote, unquote

from insightconnect_plugin_runtime.exceptions import PluginException

_GUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_TLD = r"(?:[a-z]{2,63}|xn--[a-z0-9-]{1,59})"
_TENANT_GUID = re.compile(_GUID, re.IGNORECASE)
_TENANT_DOMAIN = re.compile(rf"(?:{_LABEL}\.)+{_TLD}", re.IGNORECASE)
_PERCENT_ESCAPE = re.compile(r"%[0-9A-Fa-f]{2}")
_MAX_DOMAIN_LENGTH = 253


def normalize_tenant(value: str) -> str:
    """
    Validate a tenant identifier and return it in canonical (lowercase) form.

    Accepts a tenant GUID or a DNS-style tenant domain (for example ``contoso.onmicrosoft.com``).
    Anything else, including URLs, paths, ports, user info or whitespace inside the value, is rejected, so
    the value can only ever select a tenant on the fixed Microsoft login host.

    :raises PluginException: if the value is not a tenant GUID or a domain name
    """
    candidate = value.strip() if isinstance(value, str) else ""
    if _TENANT_GUID.fullmatch(candidate) or (
        len(candidate) <= _MAX_DOMAIN_LENGTH and _TENANT_DOMAIN.fullmatch(candidate)
    ):
        return candidate.lower()
    raise PluginException(
        cause="The tenant is not a valid tenant ID or domain.",
        assistance="Provide a tenant ID (GUID) or a domain name such as contoso.onmicrosoft.com.",
    )


def encode_user_identifier(user_id: str) -> str:
    """
    Make a user identifier (Object ID, UPN or guest UPN) safe to use as a single Graph URL path segment.

    Raw guest UPNs (``jane_subsidiary.com#EXT#@company.onmicrosoft.com``) are percent-encoded so ``#`` is not
    treated as a URL fragment. Identifiers that are already percent-encoded (``%23EXT%23``) are decoded exactly
    once before encoding, so they are never double encoded. User principal names cannot contain ``%``, so the
    presence of a valid percent escape reliably means the value is already encoded.
    """
    if not isinstance(user_id, str) or not user_id.strip():
        raise PluginException(
            cause="User ID is empty.",
            assistance="Provide a user Object ID or user principal name.",
        )
    value = user_id.strip()
    if _PERCENT_ESCAPE.search(value):
        value = unquote(value)
    if value in (".", ".."):
        raise PluginException(
            cause="User ID is not valid.",
            assistance="Provide a user Object ID or user principal name.",
        )
    return quote(value, safe="@")
