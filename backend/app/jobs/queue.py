"""Background work (§4.1): mastery updates, reports, notifications, billing events — off the tutor's hot path.

Skeleton: in-process list. Production: the `job_queue` table, claimed by a worker with
    SELECT ... FROM job_queue WHERE status='queued' AND run_after <= now()
    ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 10
"""
from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable

_QUEUE: deque[dict] = deque()
_HANDLERS: dict[str, Callable[[dict], None]] = {}


def handler(kind: str):
    def deco(fn: Callable[[dict], None]):
        _HANDLERS[kind] = fn
        return fn
    return deco


def enqueue(kind: str, payload: dict) -> None:
    _QUEUE.append({"kind": kind, "payload": payload, "enqueued_at": time.time()})


def drain() -> int:
    """Run all queued jobs (dev / tests). Returns how many ran."""
    n = 0
    while _QUEUE:
        job = _QUEUE.popleft()
        fn = _HANDLERS.get(job["kind"])
        if fn:
            fn(job["payload"])
        n += 1
    return n


def pending() -> list[dict]:
    return list(_QUEUE)


@handler("parent_alert")
def _parent_alert(payload: dict) -> None:
    # TODO: WhatsApp Business / email via notifications module, within the family's study window + consent.
    pass
