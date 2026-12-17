# Description

Look up the geolocation and network details of an IPv4 or IPv6 address with the [IP2Location.io](https://www.ip2location.io) API

# Key Features

* Look up an IPv4 or IPv6 address to get its country, region, city, coordinates, ZIP code, time zone, ASN and AS name
* Check whether an address is a public proxy, a web proxy or a Tor exit node with the `is_proxy` flag

# Requirements

* An IP2Location.io API key is optional. Without one, lookups are keyless and limited to 1,000 a day. A free key from [IP2Location.io](https://www.ip2location.io/sign-up) allows 50,000 lookups a month

# Supported Product Versions

* IP2Location.io API 2026-12-17

# Documentation

## Setup

The connection configuration accepts the following parameters:  

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|api_key|credential_secret_key|None|False|IP2Location.io API key. Leave empty to look up keyless, which allows 1,000 lookups a day|None|9de5069c5afe602b2ea0a04b66beb2c0|None|None|

Example input:

```
{
  "api_key": "9de5069c5afe602b2ea0a04b66beb2c0"
}
```

## Technical Details

### Actions


#### Lookup IP Address

This action is used to look up the geolocation and network details of an IPv4 or IPv6 address

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|address|string|None|True|IPv4 or IPv6 address to look up|None|8.8.8.8|None|None|
  
Example input:

```
{
  "address": "8.8.8.8"
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|as|string|False|Autonomous system name|Google LLC|
|asn|string|False|Autonomous system number|15169|
|city_name|string|False|City name|Mountain View|
|country_code|string|False|Two-letter ISO 3166 country code|US|
|country_name|string|False|Country name|United States of America|
|ip|string|False|The IP address that was looked up|8.8.8.8|
|is_proxy|boolean|False|Whether the address is a proxy. On the free plan this covers public proxies, web proxies and Tor exit nodes|False|
|latitude|float|False|Latitude of the city|37.38605|
|longitude|float|False|Longitude of the city|-122.08385|
|region_name|string|False|Region or state name|California|
|response|object|False|Every field the API returned for the address, which depends on the plan behind the API key|{'ip': '8.8.8.8', 'country_code': 'US', 'country_name': 'United States of America', 'region_name': 'California', 'city_name': 'Mountain View', 'latitude': 37.38605, 'longitude': -122.08385, 'zip_code': '94043', 'time_zone': '-08:00', 'asn': '15169', 'as': 'Google LLC', 'is_proxy': False}|
|time_zone|string|False|Time zone as a UTC offset, such as -08:00|-08:00|
|zip_code|string|False|ZIP or postal code|94043|
  
Example output:

```
{
  "as": "Google LLC",
  "asn": 15169,
  "city_name": "Mountain View",
  "country_code": "US",
  "country_name": "United States of America",
  "ip": "8.8.8.8",
  "is_proxy": false,
  "latitude": 37.38605,
  "longitude": -122.08385,
  "region_name": "California",
  "response": {
    "as": "Google LLC",
    "asn": "15169",
    "city_name": "Mountain View",
    "country_code": "US",
    "country_name": "United States of America",
    "ip": "8.8.8.8",
    "is_proxy": false,
    "latitude": 37.38605,
    "longitude": -122.08385,
    "region_name": "California",
    "time_zone": "-08:00",
    "zip_code": "94043"
  },
  "time_zone": "-08:00",
  "zip_code": 94043
}
```
### Triggers
  
*This plugin does not contain any triggers.*
### Tasks
  
*This plugin does not contain any tasks.*

### Custom Types
  
*This plugin does not contain any custom output types.*

## Troubleshooting

* An invalid API key fails with a 401 error. Check the key in your IP2Location.io dashboard, or leave the key empty to look up keyless
* When the keyless limit of 1,000 lookups a day, or the 50,000 monthly lookups of a Free plan key, is used up, the API answers with a 429 error and the action fails until the limit resets
* On the free plan, `time_zone` is a UTC offset such as `-08:00`, and `is_proxy` covers public proxies, web proxies and Tor exit nodes. The `response` output holds every field the API returned, which depends on the plan behind the key

# Version History

* 1.0.0 - Initial plugin - Actions: `Lookup IP Address`

# Links

* [IP2Location.io](https://www.ip2location.io)

## References

* [IP2Location.io API documentation](https://www.ip2location.io/ip2location-documentation)