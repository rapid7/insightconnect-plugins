GRAPH_BASE_URL = "https://graph.microsoft.com/v1.0"
DEFAULT_REQUESTS_TIMEOUT = 60


class Endpoint:
    """Documented Microsoft Graph paths. The access token, not the URL, selects the tenant."""

    USER_ID = "/users/{user_id}"
    USER_MEMBER_OF = "/users/{user_id}/memberOf?$count=true"
    DEVICE_ID = "/devices/{device_id}"
    DEVICES = "/devices"
    MEMBERS = "/groups/{group_id}/members?$count=true"
