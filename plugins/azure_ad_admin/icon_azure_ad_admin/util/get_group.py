from insightconnect_plugin_runtime.exceptions import PluginException


def get_group(connection, group_name: str, tenant_override: str = ""):
    # A single quote ends an OData string literal, so it is doubled
    escaped_name = group_name.replace("'", "''")
    params = {"$filter": f"displayName eq '{escaped_name}'"}
    result = connection.graph_request("GET", "/groups", tenant_override=tenant_override, params=params)
    if not result.status_code == 200:
        raise PluginException(
            cause="Get User Info failed.",
            assistance="Unexpected return code from server.",
            data=result.text,
        )

    # Return only a group with the requested name, ignoring case
    group_output = ""
    group_result = result.json()
    for group in group_result["value"]:
        if group.get("displayName", "").casefold() == group_name.casefold():
            group_output = group
            break

    if not group_output:
        raise PluginException(
            cause=f"Group with name {group_name} was not found",
            assistance=f"Please check that {group_name} exists.",
            data=result.text,
        )

    return group_output
