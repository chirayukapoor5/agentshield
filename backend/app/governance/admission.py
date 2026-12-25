"""Bound memory and request bursts for the single-process local pilot."""

from threading import Lock
from time import monotonic

from app.core.config import settings

_lock = Lock()
_buckets = {}
_window = -1
_MAX_PEERS = 4096


def admit(peer, group):
    global _window
    policy = settings.GOVERNANCE_REQUESTS_PER_MINUTE
    if not policy:
        return True
    limit = min(policy, 15) if group == "study_enrollment" else policy
    with _lock:
        window = int(monotonic() // 60)
        if window != _window:
            _buckets.clear()
            _window = window
        key = (peer, group)
        if key not in _buckets and len(_buckets) >= _MAX_PEERS:
            return False
        counter = _buckets.get(key, 0)
        if counter >= limit:
            return False
        _buckets[key] = counter + 1
        return True
