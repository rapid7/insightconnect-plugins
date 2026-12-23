def escape_odata_string(value: str) -> str:
    # A single quote inside an OData string literal is written as two single quotes
    return value.replace("'", "''")
