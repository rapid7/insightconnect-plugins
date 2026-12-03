GRAPH_HOST = "graph.microsoft.com"
GRAPH_BASE_URL = f"https://{GRAPH_HOST}/v1.0"
DEFAULT_REQUESTS_TIMEOUT = 60

# Seconds to subtract from the lifetime Microsoft reports for an access token, so that a token is
# refreshed before it can expire while a request is in flight.
TOKEN_EXPIRY_SAFETY_MARGIN = 300
# Used only when Microsoft's token response does not include a usable "expires_in".
DEFAULT_TOKEN_LIFETIME = 3600


class Endpoint:
    """Documented Microsoft Graph paths. The access token, not the URL, selects the tenant."""

    USER_ID = "/users/{user_id}"
    USER_MEMBER_OF = "/users/{user_id}/memberOf?$count=true"
    DEVICE_ID = "/devices/{device_id}"
    DEVICES = "/devices"
    MEMBERS = "/groups/{group_id}/members?$count=true"
