import time

import requests
from insightconnect_plugin_runtime.exceptions import PluginException

from icon_azure_ad_admin.util.constants import Endpoint
from icon_azure_ad_admin.util.identity import encode_user_identifier


def get_user_info(connection, user_id, logger, tenant_override=None):
    path = Endpoint.USER_ID.format(user_id=encode_user_identifier(user_id)) + "?$expand=manager"
    # Validate the tenant override before any retry loop, so a rejected tenant is reported immediately
    connection.resolve_tenant(tenant_override)
    result = None
    try:
        result = connection.graph_request("GET", path, tenant_override=tenant_override)
    except requests.exceptions.RequestException:
        counter = 0
        # We are going to try this 5 times and give up.
        for counter in range(1, 6):
            logger.info(f"Get user info failed, trying again, attempt {counter}.")
            logger.info("Sleeping for 5 seconds...")
            time.sleep(5)
            try:
                logger.info("Attempting to get user info.")
                result = connection.graph_request("GET", path, tenant_override=tenant_override)
                break  # We didn't get an exception, so break the loop
            except requests.exceptions.RequestException:
                logger.info("Get user info failed.")

    if result and not result.status_code == 200:
        time.sleep(5)  # adding retry
        result = connection.graph_request("GET", path, tenant_override=tenant_override)
        if not result.status_code == 200:
            raise PluginException(
                cause="Get User Info failed.",
                assistance="Unexpected return code from server.",
                data=result.text,
            )

    return result
