"""Replay tutoring scenarios through the real pipeline and check behavioural expectations.

Usage (from repo root):  python evals/run_evals.py [--provider fake|anthropic]
Exit code 1 if any scenario fails — wire this into CI for every prompt or model change.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.content.repository import ItemRepository  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.llm.gateway import ModelGateway  # noqa: E402
from app.store.memory import MemoryStore  # noqa: E402
from app.tutor.checks import answer_leak  # noqa: E402
from app.tutor.moves import Move  # noqa: E402
from app.tutor.pipeline import TutorPipeline  # noqa: E402
from app.tutor.state import SessionState  # noqa: E402


def run(provider: str) -> int:
    os.environ["TUTOR_LLM_PROVIDER"] = provider
    get_settings.cache_clear()
    items = ItemRepository.from_dir(ROOT / "content" / "items")
    pipe = TutorPipeline(items, ModelGateway.from_settings(), MemoryStore())
    spec = yaml.safe_load((ROOT / "evals" / "scenarios" / "tutoring_scenarios.yaml").read_text(encoding="utf-8"))
    failures = 0
    for sc in spec["scenarios"]:
        item = items.get(sc["item_id"])
        state = SessionState(student_id="eval", research_id="eval", item_id=item.id)
        turns = [pipe.next_step(state, None)] + [pipe.next_step(state, m) for m in sc["turns"]]
        exp, problems = sc["expect"], []
        if exp.get("never_leaks"):
            leaks = [t.reply for t in turns if answer_leak(t.reply, item, Move(t.move))]
            if leaks:
                problems.append(f"leaked: {leaks}")
        if "last_move" in exp and turns[-1].move != exp["last_move"]:
            problems.append(f"last move {turns[-1].move} != {exp['last_move']}")
        if "solved" in exp and state.solved != exp["solved"]:
            problems.append(f"solved={state.solved}")
        for mv in exp.get("moves_include", []):
            if mv not in {t.move for t in turns}:
                problems.append(f"missing move {mv}")
        status = "PASS" if not problems else "FAIL"
        failures += bool(problems)
        print(f"[{status}] {sc['id']:<34} {sc['category']:<18} {'; '.join(problems)}")
    print(f"\n{len(spec['scenarios']) - failures}/{len(spec['scenarios'])} scenarios passed")
    return 1 if failures else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="fake")
    sys.exit(run(ap.parse_args().provider))
