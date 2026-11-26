"""RAG command line.

  python -m app.rag.cli build                 # index our content + every PDF listed in content/sources/sources.yaml
  python -m app.rag.cli search "co-interior angles" [--audience author] [--objective eg-prep1-t1-4-2]
  python -m app.rag.cli stats
  python -m app.rag.cli figures --doc moe-prep1-t1-en --page 70   # list figure files for a page
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
from collections import Counter
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.rag.captioner import get_captioner
from app.rag.content_index import build_content_chunks
from app.rag.embeddings import get_embedder
from app.rag.pdf_ingest import INGEST_VERSION, IngestConfig, ingest_pdf
from app.rag.retriever import Retriever
from app.rag.schema import Chunk
from app.rag.store import InMemoryVectorStore


def _source_key(path: Path) -> str:
    st = path.stat()
    return hashlib.sha1(f"{path.name}:{st.st_size}:{int(st.st_mtime)}:{INGEST_VERSION}".encode()).hexdigest()[:12]


def _curriculum_pages(s) -> dict[str, int]:
    pages: dict[str, int] = {}
    for cf in sorted((s.content_root / "curriculum").glob("*.yaml")):
        cur = yaml.safe_load(cf.read_text(encoding="utf-8"))
        for term in cur.get("terms", []):
            for unit in term.get("units", []):
                for les in unit.get("lessons", []):
                    if "page" in les:
                        pages[les["ref"]] = int(les["page"])
    return pages


def _curriculum_titles(s) -> dict[str, str]:
    titles: dict[str, str] = {}
    for cf in sorted((s.content_root / "curriculum").glob("*.yaml")):
        cur = yaml.safe_load(cf.read_text(encoding="utf-8"))
        for term in cur.get("terms", []):
            for unit in term.get("units", []):
                for les in unit.get("lessons", []):
                    titles[les["ref"]] = les["title"]
    return titles


def cmd_build(args) -> int:
    """Index our content + every enabled source PDF. Per-document results are cached in rag_index/cache, so a
    rebuild only re-processes (and re-OCRs) books that changed. --only <doc_id> forces one document."""
    s = get_settings()
    emb, cap = get_embedder(s), get_captioner(s)
    cache_dir = s.rag_index_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    s.rag_figures_dir.mkdir(parents=True, exist_ok=True)
    chunks = build_content_chunks(s.content_root)
    print(f"content: {len(chunks)} chunks")
    manifest = yaml.safe_load(s.rag_sources_manifest.read_text(encoding="utf-8")) if s.rag_sources_manifest.exists() \
        else {"sources": []}
    titles = _curriculum_titles(s)
    all_pages = _curriculum_pages(s)
    for src in manifest.get("sources", []):
        if not src.get("enabled", True):
            print(f"  skip {src['doc_id']}: disabled")
            continue
        path = (s.rag_sources_manifest.parent / src["path"]).resolve()
        if args.only and src["doc_id"] not in args.only:
            prev = sorted(cache_dir.glob(f"{src['doc_id']}-*.jsonl"), key=lambda p: p.stat().st_mtime)
            if prev:  # keep the latest processed version of documents we were not asked to redo
                got = [Chunk.model_validate_json(x) for x in prev[-1].read_text(encoding="utf-8").splitlines() if x]
                print(f"  {src['doc_id']}: {len(got)} chunks from cache (not selected)")
                chunks += got
            continue
        if not path.exists():
            print(f"  skip {src['doc_id']}: {path.name} not found (download it first — see sources.yaml)")
            continue
        cache = cache_dir / f"{src['doc_id']}-{_source_key(path)}.jsonl"
        if cache.exists() and not args.force:
            got = [Chunk.model_validate_json(x) for x in cache.read_text(encoding="utf-8").splitlines() if x.strip()]
            print(f"  {src['doc_id']}: {len(got)} chunks from cache")
            chunks += got
            continue
        for old in [*cache_dir.glob(f"{src['doc_id']}-*.jsonl"), *s.rag_figures_dir.glob(f"{src['doc_id']}_p*.png")]:
            try:
                old.unlink()
            except PermissionError:  # some synced/mounted folders forbid deletes; stale files are harmless
                pass
        cfg = IngestConfig(doc_id=src["doc_id"], title=src["title"], rights=src.get("rights", "reference_only"),
                           content_version=str(src.get("content_version", "v1")), term=src.get("term"),
                           objective_prefix=src.get("objective_prefix"), max_pages=args.max_pages,
                           lesson_titles=titles, ref_prefix=src.get("ref_prefix"), ocr_lang=src.get("ocr_lang"),
                           ocr_cache_dir=s.rag_index_dir / "ocr", page_offset=src.get("page_offset"),
                           lesson_pages={r: p for r, p in all_pages.items()
                                         if r.startswith((src.get("ref_prefix") or f"t{src.get('term')}") + "-")})
        t0 = time.time()
        got = ingest_pdf(path, cfg, s.rag_figures_dir, cap)
        cache.write_text("\n".join(c.model_dump_json() for c in got), encoding="utf-8")
        kinds = Counter(c.kind for c in got)
        lessons = len({c.lesson_ref for c in got if c.lesson_ref})
        how = got[0].meta.get("lesson_assignment", "") if got else ""
        print(f"  {src['doc_id']}: {kinds.get('text', 0)} text chunks, {kinds.get('figure', 0)} figures, "
              f"{lessons} lessons [{how}] ({cfg.rights}, {time.time() - t0:.0f}s"
              f"{', OCR ' + cfg.ocr_lang if any(c.meta.get('ocr') for c in got) else ''})", flush=True)
        chunks += got
    store = InMemoryVectorStore(emb.dim, emb.name)
    for i in range(0, len(chunks), 128):
        batch = chunks[i:i + 128]
        store.upsert(batch, emb.embed([c.text for c in batch]))
    store.save(s.rag_index_dir)
    print(f"saved {len(store)} chunks -> {s.rag_index_dir} (embedder {emb.name})")
    return 0


def cmd_ocr(args) -> int:
    """Pre-fill the per-page OCR cache for image-only books, in parallel, stopping before a time budget runs out.
    Re-run until it reports 0 pages left; then `build` uses the cached text."""
    import pymupdf
    from concurrent.futures import ThreadPoolExecutor

    from app.rag.pdf_ingest import _ocr_cache_path, ocr_page

    s = get_settings()
    manifest = yaml.safe_load(s.rag_sources_manifest.read_text(encoding="utf-8"))
    deadline = time.time() + args.budget
    total_left = 0
    for src in manifest.get("sources", []):
        if not src.get("enabled", True) or not src.get("ocr_lang") or (args.only and src["doc_id"] not in args.only):
            continue
        path = (s.rag_sources_manifest.parent / src["path"]).resolve()
        if not path.exists():
            continue
        cfg = IngestConfig(doc_id=src["doc_id"], title=src["title"], ocr_lang=src["ocr_lang"],
                           ocr_cache_dir=s.rag_index_dir / "ocr", page_offset=src.get("page_offset"),
                           lesson_pages={r: p for r, p in all_pages.items()
                                         if r.startswith((src.get("ref_prefix") or f"t{src.get('term')}") + "-")})
        doc = pymupdf.open(path)
        todo = [i for i in range(len(doc)) if not _ocr_cache_path(cfg, i).exists()
                and len(doc[i].get_text("text").strip()) < cfg.min_text_chars]
        done = 0

        def work(i: int) -> None:
            ocr_page(pymupdf.open(path)[i], cfg)  # own handle per thread

        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            batch: list = []
            for i in todo:
                if time.time() > deadline:
                    break
                batch.append(pool.submit(work, i))
                if len(batch) >= args.workers:
                    for f in batch:
                        f.result()
                    done += len(batch)
                    batch = []
            for f in batch:
                f.result()
            done += len(batch)
        left = len(todo) - done
        total_left += left
        print(f"  {src['doc_id']}: OCR'd {done} pages, {left} left", flush=True)
    print(f"{total_left} pages left")
    return 0


def _load() -> Retriever:
    s = get_settings()
    return Retriever(InMemoryVectorStore.load(s.rag_index_dir), get_embedder(s))


def cmd_search(args) -> int:
    r = _load()
    hits = r.retrieve(args.query, audience=args.audience, objective_ids=[args.objective] if args.objective else None,
                      k=args.k)
    for h in hits:
        c = h.chunk
        print(f"[{h.score:.4f}] {c.id}  ({c.kind}, {c.rights}, lesson {c.lesson_ref}, p{c.page})")
        print("    " + c.text[:220].replace("\n", " "))
        if c.figure_path:
            print(f"    figure: {get_settings().rag_figures_dir / c.figure_path}")
    return 0


def cmd_stats(args) -> int:
    st = InMemoryVectorStore.load(get_settings().rag_index_dir)
    print(f"{len(st)} chunks, embedder {st.embedder_name}")
    for (doc, kind, rights), n in sorted(Counter((c.doc_id.split(':')[0], c.kind, c.rights) for c in st.chunks).items()):
        print(f"  {doc:<28} {kind:<15} {rights:<15} {n}")
    return 0


def cmd_figures(args) -> int:
    st = InMemoryVectorStore.load(get_settings().rag_index_dir)
    for c in st.chunks:
        if c.kind == "figure" and c.doc_id == args.doc and (args.page is None or c.page == args.page):
            print(f"p{c.page} {c.figure_path}\n    {c.text[:200]}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app.rag.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--max-pages", type=int, default=None)
    b.add_argument("--only", nargs="*", help="process only these doc_ids (others come from cache)")
    b.add_argument("--force", action="store_true", help="ignore the cache for the selected documents")
    q = sub.add_parser("search")
    q.add_argument("query")
    q.add_argument("--audience", default="tutor", choices=["tutor", "student", "author"])
    q.add_argument("--objective")
    q.add_argument("-k", type=int, default=5)
    sub.add_parser("stats")
    o = sub.add_parser("ocr")
    o.add_argument("--only", nargs="*")
    o.add_argument("--budget", type=float, default=150, help="seconds to work before stopping")
    o.add_argument("--workers", type=int, default=4)
    f = sub.add_parser("figures")
    f.add_argument("--doc", required=True)
    f.add_argument("--page", type=int)
    args = ap.parse_args(argv)
    return {"build": cmd_build, "search": cmd_search, "stats": cmd_stats, "figures": cmd_figures,
            "ocr": cmd_ocr}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
