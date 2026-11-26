"""Retrieval eval: share of curriculum questions whose top-k author search contains the right lesson.

Usage (repo root):  python evals/run_rag_eval.py [-k 3]
Re-run after changing the embedder, chunking or OCR settings. Also checks that no reference-only chunk reaches
the tutor audience.
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.rag.embeddings import get_embedder  # noqa: E402
from app.rag.retriever import Retriever  # noqa: E402
from app.rag.store import InMemoryVectorStore  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", type=int, default=3)
    a = ap.parse_args()
    r = Retriever(InMemoryVectorStore.load(get_settings().rag_index_dir), get_embedder())
    spec = yaml.safe_load((ROOT / "evals" / "rag_lesson_queries.yaml").read_text(encoding="utf-8"))
    hits = 0
    for item in spec["queries"]:
        got = r.retrieve(item["q"], audience="author", k=a.k)
        refs = [h.chunk.lesson_ref for h in got]
        docs = [h.chunk.doc_id.replace("moe-", "") for h in got]
        ok = any(x in item["expect"] for x in refs)
        hits += ok
        print(f"{'OK  ' if ok else 'MISS'} {item['q'][:48]:<49} want {item['expect'][0]:<10} got "
              + ", ".join(f"{x}({d})" for x, d in zip(refs, docs)))
    leaked = sum(h.chunk.rights != "student_facing" for it in spec["queries"]
                 for h in r.retrieve(it["q"], audience="tutor", k=5))
    print(f"\n{hits}/{len(spec['queries'])} queries have the right lesson in the top {a.k}; "
          f"reference-only chunks reaching the tutor: {leaked}")
    return 0 if leaked == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
