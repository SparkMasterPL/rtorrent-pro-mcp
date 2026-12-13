"""Bounded, process-local views for read-only clients."""
from collections import Counter
from datetime import datetime, timezone
from functools import wraps
import hmac
import re
import secrets
from threading import RLock
import time


class Refused(ValueError):
    """Fixed explanatory messages only."""


def synchronized(fn):
    @wraps(fn)
    def locked(self, *args, **kwargs):
        with self.lock:
            return fn(self, *args, **kwargs)
    return locked


def normalize(row, key):
    if not isinstance(row, (tuple, list)) or len(row) != 10:
        raise ValueError
    identity, done, active, requested, size, left, up, down, checking, error = row
    if not isinstance(identity, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", identity):
        raise ValueError
    flags = done, active, requested, checking, error
    if any(type(f) not in (int, bool) or f not in (0, 1) for f in flags):
        raise ValueError
    if any(type(n) is not int or not 0 <= n < 2**63 for n in (size, left, up, down)):
        raise ValueError
    if left > size or (done and left):
        raise ValueError
    state = ("hash_error" if error else "checking" if checking else
             ("seeding" if done else "downloading") if active else
             "waiting" if requested else "stopped")
    alias = hmac.digest(key, identity.lower().encode(), "sha256").hex()[:20]
    return dict(alias=alias, status=state, complete=bool(done), active=bool(active),
                requested=bool(requested), size_bytes=size, left_bytes=left,
                up_Bps=up, down_Bps=down)


class Monitor:
    def __init__(self, reader, demo=False, clock=time.monotonic):
        self.reader, self.demo, self.clock = reader, demo, clock
        self.key = secrets.token_bytes(32)
        self.lock = RLock()
        self.current = self.previous = self.last_attempt = None
        self.failed = False

    @synchronized
    def refresh(self):
        now = self.clock()
        if not self.demo and self.last_attempt is not None and now - self.last_attempt < 15:
            raise Refused("Wait at least 15 seconds between live attempts.")
        self.last_attempt = now
        try:
            raw = self.reader()
            if type(raw) is not list or len(raw) > 10000:
                raise ValueError
            rows = {}
            for row in raw:
                entry = normalize(row, self.key)
                if entry["alias"] in rows:
                    raise ValueError
                rows[entry["alias"]] = entry
        except Exception:
            self.failed = True
            raise Refused("Snapshot failed. Check server compatibility and local configuration.") from None
        self.previous = self.current
        self.current = (secrets.token_hex(8), datetime.now(timezone.utc).isoformat(), rows)
        self.failed = False
        return self.overview()

    def _view(self, token=None):
        if self.current is None:
            raise Refused("Call rt3_refresh first.")
        identifier, timestamp, rows = self.current
        if token is not None and token != identifier:
            raise Refused("Snapshot changed. Request the overview again.")
        return dict(snapshot=identifier, observed_at=timestamp,
                    demo=self.demo, last_refresh_failed=self.failed), rows

    @synchronized
    def overview(self):
        meta, rows = self._view()
        values = rows.values()
        return dict(**meta, total=len(rows), states=dict(Counter(r["status"] for r in values)),
                    down_Bps=sum(r["down_Bps"] for r in values),
                    up_Bps=sum(r["up_Bps"] for r in values),
                    outstanding=sum(not r["complete"] for r in values),
                    left_bytes=sum(r["left_bytes"] for r in values))

    @synchronized
    def page(self, snapshot, offset, limit, status):
        meta, rows = self._view(snapshot)
        if not snapshot or not 0 <= offset <= 10000 or not 1 <= limit <= 50:
            raise Refused("Invalid page bounds or snapshot.")
        if status not in ("all", "stopped", "waiting", "downloading", "seeding", "checking", "hash_error"):
            raise Refused("Unknown status.")
        matches = [r for r in rows.values() if status in ("all", r["status"])]
        matches.sort(key=lambda r: (-r["down_Bps"], r["alias"]))
        return dict(**meta, matched=len(matches), items=matches[offset:offset + limit])

    @synchronized
    def changes(self):
        meta, current = self._view()
        if self.previous is None:
            return dict(**meta, baseline_available=False)
        previous = self.previous[2]
        shared = current.keys() & previous.keys()
        return dict(**meta, baseline_available=True, previous_snapshot=self.previous[0],
                    added=len(current.keys() - previous.keys()),
                    removed=len(previous.keys() - current.keys()),
                    completed=sum(not previous[a]["complete"] and current[a]["complete"] for a in shared),
                    state_changed=sum(previous[a]["status"] != current[a]["status"] for a in shared))

    @synchronized
    def budget(self, ceiling, reserved):
        meta, rows = self._view()
        if self.failed:
            raise Refused("Refresh failed. Get a fresh snapshot first.")
        if not 1 <= ceiling <= 100000 or (reserved is not None and not 0 <= reserved <= 100000):
            raise Refused("Invalid ceiling or reservation count.")
        outstanding = sum(not r["complete"] for r in rows.values())
        free = None if reserved is None else ceiling - outstanding - reserved
        return dict(**meta, outstanding=outstanding, reserved=reserved, ceiling=ceiling,
                    available=None if free is None else max(0, free),
                    over_by=None if free is None else max(0, -free))


def demo_source():
    sequence = 0

    def read():
        nonlocal sequence
        sequence += 1
        completed = int(sequence > 1)
        return [["a" * 40, completed, 1, 1, 4096, 0 if completed else 2048,
                 80, 0 if completed else 512, 0, 0],
                ["b" * 40, 0, 0, 1, 1024, 1024, 0, 0, 0, 0],
                ["c" * 40, 0, 0, 0, 100, 100, 0, 0, 0, 1]]
    return read
