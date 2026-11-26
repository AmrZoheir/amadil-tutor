"""Free plan limits and payment-gateway abstraction (§11).

Parents are the only payers. Payment methods (Egyptian cards, wallets, local gateways) are chosen after research,
so the gateway is an interface with a null implementation for now.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol

from app.core.config import get_settings
from app.store.memory import MemoryStore

WEEK_SECONDS = 7 * 24 * 3600


@dataclass
class LimitCheck:
    allowed: bool
    reason: str | None = None


def check_free_plan(store: MemoryStore, family_id: str, student_id: str, objective_id: str | None) -> LimitCheck:
    fam = store.families[family_id]
    if fam.plan != "free":
        return LimitCheck(True)
    s = get_settings()
    since = time.time() - WEEK_SECONDS
    recent = [x for x in store.sessions.values() if x.student_id == student_id and x.started_at >= since]
    if len(recent) >= s.free_plan_weekly_sessions:
        return LimitCheck(False, f"Free plan: {s.free_plan_weekly_sessions} guided sessions per week.")
    # topic cap: TODO resolve objective per session once sessions are persisted with objective ids
    return LimitCheck(True)


class PaymentGateway(Protocol):
    def create_checkout(self, family_id: str, plan: str, amount_minor: int, currency: str) -> str: ...
    def cancel(self, gateway_ref: str) -> None: ...


class NullGateway:
    def create_checkout(self, family_id: str, plan: str, amount_minor: int, currency: str) -> str:
        raise NotImplementedError("Payment gateway not chosen yet (Phase 0 research).")

    def cancel(self, gateway_ref: str) -> None:
        raise NotImplementedError
