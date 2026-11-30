import insightconnect_plugin_runtime
from .schema import ShowCommandsInput, ShowCommandsOutput, Component, Input, Output
import netmiko

from insightconnect_plugin_runtime.exceptions import PluginException


class ShowCommands(insightconnect_plugin_runtime.Action):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="show_commands",
            description=Component.DESCRIPTION,
            input=ShowCommandsInput(),
            output=ShowCommandsOutput(),
        )
        self.device = None

    def run(self, params={}):
        self.device = self.connection.client(params.get(Input.HOST))

        try:
            # netmiko 4 gives up after 10 s by default; 400 s is the wait netmiko 3 gave with global_delay_factor 4
            return {Output.RESULTS: self.device.send_command(params.get(Input.COMMAND), read_timeout=400)}
        except (netmiko.NetMikoTimeoutException, netmiko.ReadTimeout) as error:
            raise PluginException(
                cause="Cannot connect/configure this device.",
                assistance="Please check provided connection data and try again.",
                data=error,
            ) from error
