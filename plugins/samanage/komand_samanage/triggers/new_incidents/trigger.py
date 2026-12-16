import insightconnect_plugin_runtime
import time
from .schema import NewIncidentsInput, NewIncidentsOutput
from insightconnect_plugin_runtime.exceptions import PluginException

# Custom imports below
from pathlib import Path

from insightconnect_plugin_runtime.constants import CACHE_DIR


class NewIncidents(insightconnect_plugin_runtime.Trigger):
    def __init__(self):
        super(self.__class__, self).__init__(
            name="new_incidents",
            description="Check for new incidents",
            input=NewIncidentsInput(),
            output=NewIncidentsOutput(),
        )

    def run(self, params={}):
        frequency = params.get("frequency", 10)
        cache_file_path = Path(CACHE_DIR) / "cached_incidents_ids"

        cached_ids = set(cache_file_path.read_text().split()) if cache_file_path.exists() else set()
        self.logger.info(f"Cached IDs: {cached_ids}")

        while True:
            try:
                incidents = self.connection.api.list_incidents()

                new_ids = set()

                for incident in incidents:
                    incident_id = str(incident["id"])
                    if incident_id not in cached_ids:
                        cached_ids.add(incident_id)
                        new_ids.add(incident_id)
                        self.logger.info(f"New incident found: {incident_id}")
                        self.send({"incident": incident})

                with cache_file_path.open("a") as cache_file:
                    for incident_id in new_ids:
                        self.logger.info(f"Writing incident {incident_id} to cache file")
                        cache_file.write(f"{incident_id}\n")

                time.sleep(frequency)
            except Exception as e:
                raise PluginException(f"An error occurred while reading incidents: {e}")
