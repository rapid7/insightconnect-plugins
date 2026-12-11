# Constants for query/action.py

# The way data indexing works changed on the 24/11/2022.
# For any search with most_recent_first=true 'from' must not be older than 24/11/2022
TWENTY_FOURTH_NOVEMBER = 1669248000
# 7776000 - is for three months from now.
# It is here because InsightDR keep logs for three months in hot storage
THREE_MONTHS_SECONDS = 7776000

# Constants for resource_helper.py
DEFAULT_ERROR_MESSAGE = "Unknown error occurred. Please contact support or try again later."

# Retry/backoff for transient 5xx responses from InsightIDR. A newly created record can
# take a short time to become searchable (~1-2s indexing lag), so a follow-up request can
# transiently return a 5xx. Retrying with backoff over a ~5s window (2s + 3s across the
# gaps) resolves the vast majority of these.
RETRY_MAX_ATTEMPTS = 3
RETRY_BACKOFF_SECONDS = [2, 3]
# Additive jitter (0 to N seconds) on top of each backoff so concurrent jobs that hit a
# 5xx at the same moment don't retry in lockstep. Kept additive (never subtractive) so a
# retry can't fire before the ~1-2s indexing window the backoff is sized to cover.
RETRY_JITTER_SECONDS = 1
REQUEST_TIMEOUT_SECONDS = 60
# Transient/gateway 5xx worth retrying. Permanent 5xx (e.g. 501, 505) are excluded since
# retrying cannot help.
RETRYABLE_STATUS_CODES = {500, 502, 503, 504}
# The platform gateway sometimes answers 401 with this message for a valid key, and the same request passes when it
# is sent again. Only this answer is retried, once, and only for GET; any other 401 or 403 is a rejected key.
GATEWAY_UNAUTHORIZED_MESSAGE = "Could not authenticate user/session"
# Only retry requests that are safe to repeat. POST is excluded (a committed-then-5xx
# create must not be duplicated) EXCEPT for read-only search endpoints, which are the
# primary source of the transient 5xx (e.g. investigations/_search after a just-created
# record). All other methods the plugin issues (GET, DELETE) are idempotent.
RETRYABLE_POST_ENDPOINT_SUFFIXES = ("_search", "/search")
# Per-attempt limit on a label lookup after an Advanced Query. A lookup with no limit can outlast a cloud step,
# and with the retries above a label that never answers costs about 35 seconds before the events are returned without it.
LABEL_REQUEST_TIMEOUT_SECONDS = 10

# Constants for Advanced Query on Log / Log Set action.py
# A Log Search query can stop making progress while a fresh copy of it returns in seconds, so a query whose
# progress has not changed for this many polls (one per second) is resubmitted while the step timeout allows.
STALLED_QUERY_SECONDS = 30
MAX_QUERY_RESUBMITS = 2

# Constants for Get New Alerts trigger.py
TOTAL_SIZE = 100

# Minimum trigger polling interval
MIN_FREQUENCY_SECONDS = 10
