# Description

Administrate and manage Office 365 users and licenses

# Key Features

* Add users, assign licenses, and update usage locations to automate the provisioning and management of user accounts in your Office 365 subscription
* Delete users from your Office 365 subscription
* Get a list of subscription SKUs to maintain licensing records

# Requirements

* Microsoft Office 365 Tenant ID
* Microsoft Office 365 App ID
* Microsoft Office 365 Admin API Token

# Supported Product Versions

* Microsoft Graph REST API v1.0
* Microsoft Graph REST API beta

# Documentation

## Setup

The connection configuration accepts the following parameters:  

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|app_id|string|None|True|The ID of the registered app that obtained the refresh token|None|2ad8f5e9-2d0e-4c3f-9a1b-6f1c3e2b7a40|None|None|
|app_secret|credential_token|None|True|The secret of the registered app that obtained the refresh token|None|9de5069c5afe602b2ea0a04b66beb2c0|None|None|
|tenant_id|string|None|True|The ID of the directory that identifies the tenant|None|3a522933-ae5e-2b63-96ab-3c004b4f7f10|None|None|

Example input:

```
{
  "app_id": "2ad8f5e9-2d0e-4c3f-9a1b-6f1c3e2b7a40",
  "app_secret": "9de5069c5afe602b2ea0a04b66beb2c0",
  "tenant_id": "3a522933-ae5e-2b63-96ab-3c004b4f7f10"
}
```

## Technical Details

### Actions


#### Add User

This action is used to add a user to Office365

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|account_enabled|boolean|None|True|If true, the account will be enabled|None|True|None|None|
|display_name|string|None|True|The user's display name e.g. John Doe|None|John Doe|None|None|
|force_change_password|boolean|None|True|If true, the user will have to change their password at login|None|True|None|None|
|mail_nickname|string|None|True|The mail alias for the user|None|jdoe|None|None|
|office_location|string|None|False|User Office Location|None|Boston|None|None|
|password|password|None|True|Set the user's password|None|mypassword|None|None|
|user_principal_name|string|None|True|The user principal name e.g. user@example.com|None|user@example.com|None|None|
  
Example input:

```
{
  "account_enabled": true,
  "display_name": "John Doe",
  "force_change_password": true,
  "mail_nickname": "jdoe",
  "office_location": "Boston",
  "password": "mypassword",
  "user_principal_name": "user@example.com"
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|user|object|False|Return a user object in JSON format|{'@odata.context': 'https://graph.microsoft.com/beta/$metadata#users/$entity', 'id': 'bb4c122c-cf16-443e-a1bf-bd1533a7033c', 'deletedDateTime': None, 'accountEnabled': False, 'ageGroup': None, 'businessPhones': [], 'city': None, 'createdDateTime': None, 'companyName': None, 'consentProvidedForMinor': None, 'country': None, 'department': None, 'displayName': 'john doe', 'employeeId': None, 'givenName': None, 'jobTitle': None, 'legalAgeGroupClassification': None, 'mail': None, 'mailNickname': 'john', 'mobilePhone': None, 'onPremisesDomainName': None, 'onPremisesImmutableId': None, 'onPremisesLastSyncDateTime': None, 'onPremisesSecurityIdentifier': None, 'onPremisesSamAccountName': None, 'onPremisesSyncEnabled': None, 'onPremisesUserPrincipalName': None, 'passwordPolicies': None, 'officeLocation': None, 'postalCode': None, 'preferredDataLocation': None, 'preferredLanguage': None, 'proxyAddresses': [], 'refreshTokensValidFromDateTime': '2018-07-25T18:00:21.5620544Z', 'showInAddressList': None, 'imAddresses': [], 'isResourceAccount': None, 'state': None, 'streetAddress': None, 'surname': None, 'usageLocation': None, 'userPrincipalName': 'user@example.com', 'userType': 'Member', 'assignedLicenses': [], 'assignedPlans': [], 'deviceKeys': [], 'onPremisesExtensionAttributes': {'extensionAttribute1': None, 'extensionAttribute2': None, 'extensionAttribute3': None, 'extensionAttribute4': None, 'extensionAttribute5': None, 'extensionAttribute6': None, 'extensionAttribute7': None, 'extensionAttribute8': None, 'extensionAttribute9': None, 'extensionAttribute10': None, 'extensionAttribute11': None, 'extensionAttribute12': None, 'extensionAttribute13': None, 'extensionAttribute14': None, 'extensionAttribute15': None}, 'onPremisesProvisioningErrors': [], 'passwordProfile': {'password': None, 'forceChangePasswordNextSignIn': True}, 'provisionedPlans': []}|
  
Example output:

```
{
  "user": {
    "@odata.context": "https://graph.microsoft.com/beta/$metadata#users/$entity",
    "accountEnabled": false,
    "ageGroup": null,
    "assignedLicenses": [],
    "assignedPlans": [],
    "businessPhones": [],
    "city": null,
    "companyName": null,
    "consentProvidedForMinor": null,
    "country": null,
    "createdDateTime": null,
    "deletedDateTime": null,
    "department": null,
    "deviceKeys": [],
    "displayName": "john doe",
    "employeeId": null,
    "givenName": null,
    "id": "bb4c122c-cf16-443e-a1bf-bd1533a7033c",
    "imAddresses": [],
    "isResourceAccount": null,
    "jobTitle": null,
    "legalAgeGroupClassification": null,
    "mail": null,
    "mailNickname": "john",
    "mobilePhone": null,
    "officeLocation": null,
    "onPremisesDomainName": null,
    "onPremisesExtensionAttributes": {
      "extensionAttribute1": null,
      "extensionAttribute10": null,
      "extensionAttribute11": null,
      "extensionAttribute12": null,
      "extensionAttribute13": null,
      "extensionAttribute14": null,
      "extensionAttribute15": null,
      "extensionAttribute2": null,
      "extensionAttribute3": null,
      "extensionAttribute4": null,
      "extensionAttribute5": null,
      "extensionAttribute6": null,
      "extensionAttribute7": null,
      "extensionAttribute8": null,
      "extensionAttribute9": null
    },
    "onPremisesImmutableId": null,
    "onPremisesLastSyncDateTime": null,
    "onPremisesProvisioningErrors": [],
    "onPremisesSamAccountName": null,
    "onPremisesSecurityIdentifier": null,
    "onPremisesSyncEnabled": null,
    "onPremisesUserPrincipalName": null,
    "passwordPolicies": null,
    "passwordProfile": {
      "forceChangePasswordNextSignIn": true,
      "password": null
    },
    "postalCode": null,
    "preferredDataLocation": null,
    "preferredLanguage": null,
    "provisionedPlans": [],
    "proxyAddresses": [],
    "refreshTokensValidFromDateTime": "2018-07-25T18:00:21.5620544Z",
    "showInAddressList": null,
    "state": null,
    "streetAddress": null,
    "surname": null,
    "usageLocation": null,
    "userPrincipalName": "user@example.com",
    "userType": "Member"
  }
}
```

#### Assign License To User

This action is used to assigns a license to a given user

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|sku_id|string|None|True|ID for SKU to be applied|None|6fd2c87f-b296-42f0-b197-1e91e994b900|None|None|
|user_principal_name|string|None|True|The user principal name to delete|None|user@example.com|None|None|
  
Example input:

```
{
  "sku_id": "6fd2c87f-b296-42f0-b197-1e91e994b900",
  "user_principal_name": "user@example.com"
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|success|boolean|False|True if successful|True|
  
Example output:

```
{
  "success": true
}
```

#### Delete User

This action is used to remove a user's access to Office365

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|user_principal_name|string|None|True|The user principal name to delete|None|user@example.com|None|None|
  
Example input:

```
{
  "user_principal_name": "user@example.com"
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|success|boolean|False|Return true if it worked|True|
  
Example output:

```
{
  "success": true
}
```

#### Get Subscribed SKUs

This action is used to gets a list of commercial subscriptions that an organization has acquired

##### Input
  
*This action does not contain any inputs.*

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|sku_item|[]skuItem|True|Information about a given SKU|[{"capabilityStatus": "Enabled", "consumedUnits": 14, "id": "48a80680-7326-48cd-9935-b556b81d3a4e_c7df2760-2c81-4ef7-b578-5b5392b571df", "skuId": "c7df2760-2c81-4ef7-b578-5b5392b571df", "skuPartNumber": "ENTERPRISEPREMIUM", "appliesTo": "User", "servicePlans": [{"servicePlanId": "8c098270-9dd4-4350-9b30-ba4703f3b36b", "servicePlanName": "ADALLOM_S_O365", "appliesTo": "User"}]}]|
  
Example output:

```
{
  "sku_item": [
    {
      "appliesTo": "User",
      "capabilityStatus": "Enabled",
      "consumedUnits": 14,
      "id": "48a80680-7326-48cd-9935-b556b81d3a4e_c7df2760-2c81-4ef7-b578-5b5392b571df",
      "servicePlans": [
        {
          "appliesTo": "User",
          "servicePlanId": "8c098270-9dd4-4350-9b30-ba4703f3b36b",
          "servicePlanName": "ADALLOM_S_O365"
        }
      ],
      "skuId": "c7df2760-2c81-4ef7-b578-5b5392b571df",
      "skuPartNumber": "ENTERPRISEPREMIUM"
    }
  ]
}
```

#### Lookup User by Email

This action is used to get contact details of a user from an email

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|email_address|string|None|True|Email address to search on|None|user@example.com|None|None|
  
Example input:

```
{
  "email_address": "user@example.com"
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|user|object|False|Metadata of the user matching the search in JSON format|{'@odata.context': 'https://graph.microsoft.com/v1.0/$metadata#users', 'value': [{'businessPhones': [], 'displayName': 'Jane Doe', 'givenName': 'Jane', 'id': '08383205-8s5r-3sk8-7s43-c8su7ffl48fb', 'jobTitle': 'Example Human', 'mail': None, 'mobilePhone': None, 'officeLocation': None, 'preferredLanguage': None, 'surname': 'Doe', 'userPrincipalName': 'user@example.com'}]}|
  
Example output:

```
{
  "user": {
    "@odata.context": "https://graph.microsoft.com/v1.0/$metadata#users",
    "value": [
      {
        "businessPhones": [],
        "displayName": "Jane Doe",
        "givenName": "Jane",
        "id": "08383205-8s5r-3sk8-7s43-c8su7ffl48fb",
        "jobTitle": "Example Human",
        "mail": null,
        "mobilePhone": null,
        "officeLocation": null,
        "preferredLanguage": null,
        "surname": "Doe",
        "userPrincipalName": "user@example.com"
      }
    ]
  }
}
```

#### Update Usage Location

This action is used to updates usage location for a given user

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|location|string|None|True|A two letter country code (ISO standard 3166)|None|US|None|None|
|user_principal_name|string|None|True|The user principal name to update e.g. user@example.com|None|user@example.com|None|None|
  
Example input:

```
{
  "location": "US",
  "user_principal_name": "user@example.com"
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|success|boolean|False|True if successful|True|
  
Example output:

```
{
  "success": true
}
```
### Triggers
  
*This plugin does not contain any triggers.*
### Tasks
  
*This plugin does not contain any tasks.*

### Custom Types
  
**serviceItem**

|Name|Type|Default|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- | :--- |
|Applies To|string|None|True|Entity SKU applies to|None|
|Service Plan ID|string|None|True|Service plan ID|None|
|Service Plan Name|string|None|True|Service plan name|None|
  
**skuItem**

|Name|Type|Default|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- | :--- |
|appliesTo|string|None|True|Entity SKU applies to|None|
|Capability Status|string|None|True|Availability of SKU|None|
|Consumed Units|integer|None|False|Consumed units|None|
|ID|string|None|False|SKU team ID|None|
|Service Plans|[]serviceItem|None|True|List of service plans|None|
|SKU ID|string|None|True|SKU ID|None|
|SKU Part Number|string|None|True|SKU part number|None|


## Troubleshooting
  
*This plugin does not contain a troubleshooting.*

# Version History

* 1.4.1 - `Lookup User by Email`: Fixed lookups for email addresses containing a single quote | All actions: Added a request timeout and a clear error when a request fails | `Get Subscribed SKUs`: Return an error when the request is not successful | SDK bump to 6.6.1
* 1.4.0 - New action Lookup User By Email
* 1.3.1 - Spec file and help changes for the Extension Library
* 1.2.1 - Fix issue where input was undefined in Add and Delete User actions | Add office location to Add User action
* 1.2.0 - New actions Get Subscribed SKUs and Assign License
* 1.1.1 - Fix security bug where `password` field in Create User action was not masked
* 1.1.0 - Add new Add User action
* 1.0.0 - Initial plugin

# Links

* [Microsoft 365](https://www.microsoft.com/microsoft-365)

## References

* [Graph API](https://developer.microsoft.com/en-us/graph/docs/concepts/use_the_api)