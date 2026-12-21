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
  
*This plugin does not contain any supported product versions.*

# Documentation

## Setup

The connection configuration accepts the following parameters:  

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|app_id|string|None|True|The ID of the registered app that obtained the refresh token|None|None|None|None|
|app_secret|credential_token|None|True|The secret of the registered app that obtained the refresh token|None|None|None|None|
|tenant_id|string|None|True|The ID of the directory that identifies the tenant|None|None|None|None|

Example input:

```
{
  "app_id": "",
  "app_secret": {
    "domain": "",
    "token": ""
  },
  "tenant_id": ""
}
```

## Technical Details

### Actions


#### Add User

This action is used to add a user to Office365

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|account_enabled|boolean|None|True|If true, the account will be enabled|None|None|None|None|
|display_name|string|None|True|The user's display name e.g. John Doe|None|None|None|None|
|force_change_password|boolean|None|True|If true, the user will have to change their password at login|None|None|None|None|
|mail_nickname|string|None|True|The mail alias for the user|None|None|None|None|
|office_location|string|None|False|User Office Location|None|None|None|None|
|password|password|None|True|Set the user's password|None|None|None|None|
|user_principal_name|string|None|True|The user principal name e.g. user@example.com|None|None|None|None|
  
Example input:

```
{
  "account_enabled": true,
  "display_name": "",
  "force_change_password": true,
  "mail_nickname": "",
  "office_location": "",
  "password": "",
  "user_principal_name": ""
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|user|object|False|Return a user object in JSON format|None|
  
Example output:

```
{
  "user": {}
}
```

#### Assign License To User

This action is used to assigns a license to a given user

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|sku_id|string|None|True|ID for SKU to be applied|None|None|None|None|
|user_principal_name|string|None|True|The user principal name to delete|None|None|None|None|
  
Example input:

```
{
  "sku_id": "",
  "user_principal_name": ""
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|success|boolean|False|True if successful|None|
  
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
|user_principal_name|string|None|True|The user principal name to delete|None|None|None|None|
  
Example input:

```
{
  "user_principal_name": ""
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|success|boolean|False|Return true if it worked|None|
  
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
|sku_item|[]skuItem|True|Information about a given SKU|None|
  
Example output:

```
{
  "sku_item": [
    {
      "Capability Status": "",
      "Consumed Units": 0,
      "ID": {},
      "SKU ID": {},
      "SKU Part Number": {},
      "Service Plans": [
        {
          "Applies To": {},
          "Service Plan ID": {},
          "Service Plan Name": {}
        }
      ],
      "appliesTo": {}
    }
  ]
}
```

#### Lookup User by Email

This action is used to get contact details of a user from an email

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|email_address|string|None|True|Email address to search on|None|None|None|None|
  
Example input:

```
{
  "email_address": ""
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|user|object|False|Metadata of the user matching the search in JSON format|None|
  
Example output:

```
{
  "user": {}
}
```

#### Update Usage Location

This action is used to updates usage location for a given user

##### Input

|Name|Type|Default|Required|Description|Enum|Example|Placeholder|Tooltip|
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
|location|string|None|True|A two letter country code (ISO standard 3166)|None|None|None|None|
|user_principal_name|string|None|True|The user principal name to update e.g. user@example.com|None|None|None|None|
  
Example input:

```
{
  "location": "",
  "user_principal_name": ""
}
```

##### Output

|Name|Type|Required|Description|Example|
| :--- | :--- | :--- | :--- | :--- |
|success|boolean|False|True if successful|None|
  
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

* 1.4.1 - `Lookup User by Email`: Fixed lookups for email addresses containing a single quote | Reported a clear error when the request fails | SDK bump to 6.6.1
* 1.4.0 - New action Lookup User By Email
* 1.3.1 - Spec file and help changes for the Extension Library
* 1.2.1 - Fix issue where input was undefined in Add and Delete User actions | Add office location to Add User action
* 1.2.0 - New actions Get Subscribed SKUs and Assign License
* 1.1.1 - Fix security bug where `password` field in Create User action was not masked
* 1.1.0 - Add new Add User action
* 1.0.0 - Initial plugin

# Links
  
*This plugin does not contain any links.*

## References

* [Graph API](https://developer.microsoft.com/en-us/graph/docs/concepts/use_the_api)