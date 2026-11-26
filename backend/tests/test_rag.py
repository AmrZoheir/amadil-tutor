from pathlib import Path

import numpy as np

from app.core.config import get_settings
from app.rag.content_index import build_content_chunks
from app.rag.embeddings import HashingEmbedder
from app.rag.pdf_ingest import IngestConfig, ingest_pdf
from app.rag.retriever import Retriever
from app.rag.schema import Chunk
from app.rag.store import InMemoryVectorStore
from app.rag.text import chunk_paragraphs
from tests.fixtures.make_sample_pdf import make_sample_pdf


def _retriever(chunks: list[Chunk]) -> Retriever:
    emb = HashingEmbedder(256)
    st = InMemoryVectorStore(emb.dim, emb.name)
    st.upsert(chunks, emb.embed([c.text for c in chunks]))
    return Retriever(st, emb)


def test_hashing_embedder_is_deterministic_and_normalised():
    e = HashingEmbedder(128)
    a, b = e.embed(["corresponding angles are equal"]), e.embed(["corresponding angles are equal"])
    assert np.allclose(a, b) and np.isclose(np.linalg.norm(a), 1)


def test_chunking_respects_size():
    text = "\n\n".join(["word " * 100] * 10)
    parts = chunk_paragraphs(text, max_chars=1200, overlap=100)
    assert len(parts) > 1 and all(len(p) <= 1400 for p in parts)


def test_content_index_has_explanations_examples_and_diagrams():
    chunks = build_content_chunks(get_settings().content_root)
    kinds = {c.kind for c in chunks}
    assert {"explanation", "worked_example", "diagram"} <= kinds
    assert all(c.rights == "student_facing" for c in chunks)
    assert all("diagram_spec" in c.meta for c in chunks if c.kind == "diagram")


def test_retrieval_finds_the_right_lesson():
    r = _retriever(build_content_chunks(get_settings().content_root))
    top = r.retrieve("co-interior angles add up to 180", k=3)
    assert top and top[0].chunk.lesson_ref == "t1-4-2"
    top = r.retrieve("check the answer by substitution", objective_ids=["eg-prep1-t1-2-2"], k=2)
    assert all("eg-prep1-t1-2-2" in h.chunk.objective_ids for h in top)


def test_reference_only_never_reaches_tutor_or_student():
    ref = Chunk(id="moe:1", doc_id="moe", source_title="Ministry book", kind="text", rights="reference_only",
                text="co-interior angles are supplementary — ministry wording")
    ours = Chunk(id="ours:1", doc_id="ours", source_title="Notes", kind="explanation", rights="student_facing",
                 text="co-interior angles add up to 180")
    r = _retriever([ref, ours])
    assert {h.chunk.id for h in r.retrieve("co-interior angles", audience="tutor")} == {"ours:1"}
    assert {h.chunk.id for h in r.retrieve("co-interior angles", audience="student")} == {"ours:1"}
    assert "moe:1" in {h.chunk.id for h in r.retrieve("co-interior angles", audience="author")}


def test_store_round_trip(tmp_path):
    emb = HashingEmbedder(64)
    st = InMemoryVectorStore(emb.dim, emb.name)
    c = Chunk(id="a", doc_id="d", source_title="t", kind="text", rights="student_facing", text="triangle angles")
    st.upsert([c], emb.embed([c.text]))
    st.save(tmp_path)
    back = InMemoryVectorStore.load(tmp_path)
    assert len(back) == 1 and back.get("a").text == "triangle angles"


def test_pdf_ingest_text_by_lesson_and_figures(tmp_path):
    pdf = make_sample_pdf(tmp_path / "book.pdf")
    cfg = IngestConfig(doc_id="book", title="Sample book", term=1, objective_prefix="eg-prep1-t1")
    chunks = ingest_pdf(pdf, cfg, tmp_path / "figs")
    text = [c for c in chunks if c.kind == "text"]
    figs = [c for c in chunks if c.kind == "figure"]
    # TOC lines with dot leaders are not lessons; real headings are
    assert {c.lesson_ref for c in text} == {None, "t1-4-2", "t1-4-3"}
    assert any("eg-prep1-t1-4-2" in c.objective_ids for c in text)
    # 2 vector figures + 1 raster image; the page-wide rule is not a figure
    assert sorted((c.page, c.lesson_ref) for c in figs) == [(2, "t1-4-2"), (3, "t1-4-3"), (3, "t1-4-3")]
    assert all((tmp_path / "figs" / c.figure_path).stat().st_size > 0 for c in figs)
    assert all(c.rights == "reference_only" for c in chunks)
    # the parallel-lines figure crop includes its "65" label
    p2 = next(c for c in figs if c.page == 2)
    assert "65" in p2.text and p2.meta["bbox"][1] <= 215


def test_pdf_figures_are_retrievable_for_authors_only(tmp_path):
    pdf = make_sample_pdf(tmp_path / "book.pdf")
    chunks = ingest_pdf(pdf, IngestConfig(doc_id="book", title="Sample", term=1), Path(tmp_path / "figs"))
    r = _retriever(chunks)
    assert r.retrieve("parallel lines figure", audience="tutor") == []
    hits = r.retrieve("parallel lines figure find x", audience="author", kinds={"figure"})
    assert hits and hits[0].chunk.page == 2


def test_lesson_headings_split_lines_and_unit_overview():
    from app.rag.pdf_ingest import find_lesson_headings
    # ministry layout: number on its own line with thin spaces, title on the next line
    assert [(u, l, t) for _, u, l, t in find_lesson_headings(["Get Ready!", "2 - 2", "Linear Equations"])] \
        == [("2", "2", "Linear Equations")]
    # not a heading: arithmetic followed by punctuation
    assert find_lesson_headings(["5 – 3", ","]) == []
    # unit overview pages list several lessons (the ingester ignores pages with more than one)
    assert len(find_lesson_headings(["2-1 Mathematical Expressions and Formulas", "2-2 Linear Equations"])) == 2


def test_arabic_lesson_headings():
    from app.rag.pdf_ingest import find_lesson_headings
    assert [(u, l) for _, u, l, _ in find_lesson_headings(["1-1 الأعداد الحقيقية"])] == [("1", "1")]
    # visual-order extraction puts the number after the title
    assert [(u, l) for _, u, l, _ in find_lesson_headings(["الفترات والعمليات عليها1-2"])] == [("1", "2")]
    # contents-page lines with dot leaders are not headings
    assert find_lesson_headings(["2 . . . . . . . . الأعداد الحقيقية1-1"]) == []


def test_ocr_fallback_on_image_only_pdf(tmp_path):
    import shutil

    import pymupdf
    import pytest
    if not shutil.which("tesseract"):
        pytest.skip("tesseract not installed")
    src = pymupdf.open(make_sample_pdf(tmp_path / "book.pdf"))
    flat = pymupdf.open()
    for page in src:  # rasterise every page: no text layer left, like the ministry scans
        pix = page.get_pixmap(dpi=200)
        p = flat.new_page(width=page.rect.width, height=page.rect.height)
        p.insert_image(p.rect, pixmap=pix)
    flat.save(tmp_path / "scan.pdf")
    assert not pymupdf.open(tmp_path / "scan.pdf")[1].get_text().strip()
    cfg = IngestConfig(doc_id="scan", title="Scan", term=1, ocr_lang="eng", ref_prefix="p2-t1")
    chunks = ingest_pdf(tmp_path / "scan.pdf", cfg, tmp_path / "figs")
    text = [c for c in chunks if c.kind == "text"]
    assert {"p2-t1-4-2", "p2-t1-4-3"} <= {c.lesson_ref for c in text}
    assert any("transversal" in c.text.lower() for c in text)
    assert all(c.meta.get("ocr") for c in chunks)
