import threading
import time
from typing import Callable, Dict, Optional, Tuple


class TokenCache:
    """
    Thread-safe access token cache keyed by tenant.

    Tokens are only ever returned for the exact key they were stored under, so a token issued for one
    tenant can never be served for another. A separate lock per tenant lets different tenants authenticate
    in parallel while serialising concurrent refreshes of the same tenant.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._guard = threading.Lock()
        self._entries: Dict[str, Tuple[str, float]] = {}
        self._tenant_locks: Dict[str, threading.Lock] = {}

    def tenant_lock(self, key: str) -> threading.Lock:
        with self._guard:
            return self._tenant_locks.setdefault(key, threading.Lock())

    def get(self, key: str) -> Optional[str]:
        with self._guard:
            entry = self._entries.get(key)
            if entry and self._clock() < entry[1]:
                return entry[0]
            return None

    def put(self, key: str, token: str, ttl_seconds: float) -> None:
        with self._guard:
            self._entries[key] = (token, self._clock() + ttl_seconds)

    def invalidate(self, key: str, token: Optional[str] = None) -> None:
        """Drop the entry for key. If token is given, only drop it when it is still the cached one."""
        with self._guard:
            entry = self._entries.get(key)
            if entry and (token is None or entry[0] == token):
                del self._entries[key]
