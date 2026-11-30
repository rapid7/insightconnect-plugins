"""
Map the GreyNoise IP Lookup (v3) response, as returned by the `ip_lookup` action,
to the outputs of the legacy `context_lookup` and `riot_lookup` actions.
"""

from typing import Any, Dict, Optional

import pendulum

VIZ_BASE_URL = "https://viz.greynoise.io/ip/"


def _to_rfc3339(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        return pendulum.parse(value).to_rfc3339_string()
    except (ValueError, TypeError):  # pendulum's ParserError is a ValueError
        return value


def _drop_none(data: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None}


def _map_metadata(metadata: Dict[str, Any], scanner: Dict[str, Any]) -> Dict[str, Any]:
    return _drop_none(
        {
            "asn": metadata.get("asn"),
            "category": metadata.get("category"),
            "city": metadata.get("source_city"),
            "country": metadata.get("source_country"),
            "country_code": metadata.get("source_country_code"),
            "organization": metadata.get("organization"),
            "os": metadata.get("os"),
            "rdns": metadata.get("rdns"),
            "region": metadata.get("region"),
            "tor": scanner.get("tor"),
            "sensor_count": metadata.get("sensor_count"),
            "sensor_hits": metadata.get("sensor_hits"),
            "destination_countries": metadata.get("destination_countries"),
            "destination_country_codes": metadata.get("destination_country_codes"),
            "source_country": metadata.get("source_country"),
            "source_country_code": metadata.get("source_country_code"),
        }
    )


def _map_raw_data(raw_data: Dict[str, Any]) -> Dict[str, Any]:
    http = raw_data.get("http") or {}
    web = _drop_none({"paths": http.get("path"), "useragents": http.get("useragent")})
    return _drop_none(
        {
            "hassh": raw_data.get("hassh"),
            "ja3": raw_data.get("ja3"),
            "scan": raw_data.get("scan"),
            "web": web or None,
        }
    )


def map_to_context_output(ip_lookup_output: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build the legacy Context IP Lookup output from the IP Lookup output.

    :param ip_lookup_output: Output of the `ip_lookup` action
    :return: Output matching the `context_lookup` output schema
    """
    scanner = ip_lookup_output.get("internet_scanner_intelligence") or {}
    seen = bool(scanner.get("found"))

    tags = [
        tag.get("name")
        for tag in scanner.get("tags") or []
        if isinstance(tag, dict) and tag.get("name")
    ]
    last_seen = scanner.get("last_seen") or scanner.get("last_seen_timestamp")

    output = {
        "ip": ip_lookup_output.get("ip"),
        "seen": seen,
        "first_seen": _to_rfc3339(scanner.get("first_seen")),
        "last_seen": _to_rfc3339(last_seen),
        "tags": tags,
        "actor": scanner.get("actor"),
        "spoofable": scanner.get("spoofable"),
        "classification": scanner.get("classification"),
        "cve": scanner.get("cves") or [],
        "bot": scanner.get("bot"),
        "vpn": scanner.get("vpn"),
        "vpn_service": scanner.get("vpn_service"),
        "metadata": _map_metadata(scanner.get("metadata") or {}, scanner),
        "raw_data": _map_raw_data(scanner.get("raw_data") or {}),
    }
    if seen:
        output["viz_url"] = (
            ip_lookup_output.get("viz_url") or f"{VIZ_BASE_URL}{output['ip']}"
        )
    return _drop_none(output)


def map_to_riot_output(ip_lookup_output: Dict[str, Any]) -> Dict[str, Any]:
    """
    Build the legacy RIOT IP Lookup output from the IP Lookup output.

    :param ip_lookup_output: Output of the `ip_lookup` action
    :return: Output matching the `riot_lookup` output schema
    """
    business = ip_lookup_output.get("business_service_intelligence") or {}
    riot = bool(business.get("found"))

    output = {
        "ip": ip_lookup_output.get("ip"),
        "riot": riot,
        "description": business.get("description"),
        "name": business.get("name"),
        "category": business.get("category"),
        "explanation": business.get("explanation"),
        "last_updated": business.get("last_updated"),
        "reference": business.get("reference"),
        "trust_level": business.get("trust_level"),
    }
    if riot:
        output["viz_url"] = (
            ip_lookup_output.get("viz_url") or f"{VIZ_BASE_URL}{output['ip']}"
        )
    return _drop_none(output)
