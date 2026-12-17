import insightconnect_plugin_runtime
from insightconnect_plugin_runtime.helper import clean
from insightconnect_plugin_runtime.telemetry import auto_instrument

from .schema import LookupIpAddressInput, LookupIpAddressOutput, Input, Output, Component

# Custom imports below

FIELDS = (
    Output.IP,
    Output.COUNTRY_CODE,
    Output.COUNTRY_NAME,
    Output.REGION_NAME,
    Output.CITY_NAME,
    Output.LATITUDE,
    Output.LONGITUDE,
    Output.ZIP_CODE,
    Output.TIME_ZONE,
    Output.ASN,
    Output.AS,
    Output.IS_PROXY,
)


class LookupIpAddress(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="lookup_ip_address",
            description=Component.DESCRIPTION,
            input=LookupIpAddressInput(),
            output=LookupIpAddressOutput(),
        )

    @auto_instrument
    def run(self, params={}):
        # START INPUT BINDING - DO NOT REMOVE - ANY INPUTS BELOW WILL UPDATE WITH YOUR PLUGIN SPEC AFTER REGENERATION
        address = params.get(Input.ADDRESS)
        # END INPUT BINDING - DO NOT REMOVE
        self.logger.info("Looking up %s", address)
        response = self.connection.client.lookup(address)
        output = {field: response.get(field) for field in FIELDS}
        for field in (Output.LATITUDE, Output.LONGITUDE):
            if isinstance(output.get(field), int):
                output[field] = float(output[field])
        output[Output.RESPONSE] = response
        return clean(output)
