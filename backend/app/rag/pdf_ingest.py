"""PDF ingestion: text by lesson + figures (embedded images AND vector drawings), with captions.

Textbook diagrams are mostly vector drawings (lines, arcs, polygons), not embedded images, so both are handled:
  1. raster images  -> page.get_image_rects()
  2. vector figures -> page.get_drawings(), clustered into regions (rules/borders filtered out)
Each figure region is rendered to PNG (labels inside the region come along), captioned, and indexed as a
`figure` chunk tied to the current lesson.

PyMuPDF is AGPL-licensed — fine for internal ingestion tooling; review licensing before shipping it in a product.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import logging
from collections import Counter
import subprocess

import pymupdf

from app.rag.captioner import Captioner, ContextCaptioner
from app.rag.schema import Chunk, Rights
from app.rag.text import chunk_paragraphs

log = logging.getLogger(__name__)
INGEST_VERSION = "6"  # bump when extraction logic changes, to invalidate cached results

# "2-2 Linear Equations" / "2 - 2  Linear Equations" on its own line. TOC lines (with dot leaders + page numbers)
# don't match because the title must end the line.
LESSON_RE = re.compile(r"^\s*(\d{1,2})\s*[-–]\s*(\d{1,2})\s+([A-Z][A-Za-z ,&'()\-]{2,80}?)\s*$")
_AR = "\u0600-\u06FF"
# Arabic headings: '1-1 الأعداد الحقيقية' or, in visual-order extraction, 'الأعداد الحقيقية1-1'
LESSON_AR_RE = re.compile(rf"^\s*(\d)\s*[-–]\s*(\d)\s+([{_AR}][{_AR} ،,()\-]{{2,60}}?)\s*$")
LESSON_AR_REV_RE = re.compile(rf"^\s*([{_AR}][{_AR} ،,()\-]{{2,60}}?)\s*(\d)\s*[-–]\s*(\d)\s*$")


@dataclass
class IngestConfig:
    doc_id: str
    title: str
    rights: Rights = "reference_only"
    content_version: str = "v1"
    term: int | None = None  # used to build lesson refs like t1-2-2
    objective_prefix: str | None = None  # e.g. "eg-prep1-t1" -> objective eg-prep1-t1-2-2
    min_figure_pt: float = 60.0  # smallest figure side, in PDF points
    dpi: int = 150
    max_pages: int | None = None
    lesson_titles: dict[str, str] | None = None  # ref -> canonical title (from content/curriculum), fixes wrapped titles
    ref_prefix: str | None = None  # lesson-ref prefix; default "t<term>" (Prep 1), e.g. "p2-t1" for Prep 2
    ocr_lang: str | None = None  # tesseract language(s) for image-only pages, e.g. "eng", "ara", "ara+eng"
    ocr_dpi: int = 250
    min_text_chars: int = 40  # a page with less extractable text than this is treated as image-only
    ocr_cache_dir: Path | None = None  # per-page OCR text cache (rag_index/ocr/<doc_id>/pNNNN.txt)
    lesson_pages: dict[str, int] | None = None  # ref -> printed page where the lesson starts (book contents)
    page_offset: int | None = None  # pdf_page - printed_page, if known (else inferred from detected headings)


_NUM_ONLY = re.compile(r"^\W*(\d{1,2})\s*[-–]\s*(\d{1,2})\W*$")  # '1 - 1' (incl. thin spaces) on its own line
_TITLE = re.compile(r"^\s*([A-Z][A-Za-z ,&'’()\-]{2,80}?)\s*$")


def find_lesson_headings(lines: list[str]) -> list[tuple[int, str, str, str]]:
    """Lesson headings on a page as (line index, unit, lesson, title).

    Handles both layouts: '2-2 Linear Equations' on one line, and the number on one line with the title on the
    next (the ministry books use thin spaces: '2\u2009-\u20092' / 'Linear Equations')."""
    found = []
    for i, line in enumerate(lines):
        m = LESSON_RE.match(line) or LESSON_AR_RE.match(line)
        if m:
            found.append((i, m.group(1), m.group(2), m.group(3).strip()))
            continue
        m = LESSON_AR_REV_RE.match(line)
        if m and not re.search(r"\.{3,}", line):
            found.append((i, m.group(2), m.group(3), m.group(1).strip()))
            continue
        m = _NUM_ONLY.match(line)
        if m and i + 1 < len(lines):
            t = _TITLE.match(lines[i + 1])
            if t:
                found.append((i, m.group(1), m.group(2), t.group(1).strip()))
                continue
            # OCR layout: 'Lesson' / '3-2' / '= Learning Outcomes' / "Pythagoras' Theorem" — look a few lines ahead,
            # but only when a 'Lesson' label sits right above the number (exercise numbers have none)
            if any(re.match(r"^\W*(lesson|الدرس)\W*$", x.strip(), re.I) for x in lines[max(0, i - 2):i]):
                for nxt in lines[i + 1:i + 5]:
                    t = _TITLE.match(nxt.replace("’", "'"))
                    if t and not re.search(r"learning outcomes|get ready|نواتج", t.group(1), re.I):
                        found.append((i, m.group(1), m.group(2), t.group(1).strip()))
                        break
                else:
                    # labelled lesson number with no readable title (Arabic editions): title comes from curriculum
                    found.append((i, m.group(1), m.group(2), ""))
    return found


def _lesson_ref(cfg: IngestConfig, u: str, l: str) -> str:
    prefix = cfg.ref_prefix or (f"t{cfg.term}" if cfg.term else None)
    return f"{prefix}-{u}-{l}" if prefix else f"{u}-{l}"


def page_text(page: pymupdf.Page, cfg: IngestConfig) -> tuple[str, bool]:
    """Text of a page; OCR (tesseract) when the PDF has no usable text layer. Returns (text, used_ocr).

    Some ministry PDFs are flattened scans, or have their text converted to outlines, so get_text() is empty.
    Set TESSDATA_PREFIX if the language data lives outside the system folder.
    """
    text = page.get_text("text")
    if len(text.strip()) >= cfg.min_text_chars or not cfg.ocr_lang:
        return text, False
    cached = _ocr_cache_path(cfg, page.number)
    if cached and cached.exists():
        return cached.read_text(encoding="utf-8"), True
    return ocr_page(page, cfg), True


def _ocr_cache_path(cfg: IngestConfig, pno: int) -> Path | None:
    return (cfg.ocr_cache_dir / cfg.doc_id / f"p{pno + 1:04d}.txt") if cfg.ocr_cache_dir else None


def ocr_page(page: pymupdf.Page, cfg: IngestConfig) -> str:
    """OCR one page with tesseract and store it in the page cache (so long books can be processed in slices)."""
    png = page.get_pixmap(dpi=cfg.ocr_dpi).tobytes("png")
    try:
        out = subprocess.run(["tesseract", "stdin", "stdout", "-l", cfg.ocr_lang, "--psm", "3"], input=png,
                             capture_output=True, timeout=180)
        text = out.stdout.decode("utf-8", "ignore")
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("OCR failed on page %s: %s", page.number + 1, exc)
        return ""
    cached = _ocr_cache_path(cfg, page.number)
    if cached:
        cached.parent.mkdir(parents=True, exist_ok=True)
        cached.write_text(text, encoding="utf-8")
    return text


def _cluster(rects: list[pymupdf.Rect], gap: float = 10.0) -> list[pymupdf.Rect]:
    """Union rectangles that touch or lie within `gap` points of each other (repeat until stable)."""
    boxes = [pymupdf.Rect(r) for r in rects]
    merged = True
    while merged:
        merged = False
        out: list[pymupdf.Rect] = []
        while boxes:
            b = boxes.pop()
            grown = pymupdf.Rect(b.x0 - gap, b.y0 - gap, b.x1 + gap, b.y1 + gap)
            i = 0
            while i < len(boxes):
                if grown.intersects(boxes[i]):
                    b |= boxes.pop(i)
                    grown = pymupdf.Rect(b.x0 - gap, b.y0 - gap, b.x1 + gap, b.y1 + gap)
                    merged = True
                else:
                    i += 1
            out.append(b)
        boxes = out
    return boxes


def _drawing_bounds(d: dict) -> pymupdf.Rect:
    """Bounds from the path's own points — d['rect'] can under-report for multi-segment paths."""
    r = pymupdf.Rect(d["rect"])
    for it in d.get("items", []):
        for el in it[1:]:
            if isinstance(el, pymupdf.Point):
                r |= el
            elif isinstance(el, (pymupdf.Rect, pymupdf.Quad)):
                r |= pymupdf.Rect(el.rect if isinstance(el, pymupdf.Quad) else el)
    return r


def _absorb_labels(page: pymupdf.Page, region: pymupdf.Rect, reach: float = 16.0) -> pymupdf.Rect:
    """Pull short text labels sitting on or just outside the figure (angle values, vertex names) into the crop."""
    zone = pymupdf.Rect(region.x0 - reach, region.y0 - reach, region.x1 + reach, region.y1 + reach)
    out = pymupdf.Rect(region)
    for x0, y0, x1, y1, word, *_ in page.get_text("words"):
        wr = pymupdf.Rect(x0, y0, x1, y1)
        if len(word) <= 6 and zone.contains(wr):
            out |= wr
    return out


MAX_FIGURE_PAGE_SHARE = 0.45  # bigger than this = a page layout, not a figure
MAX_TEXT_WORDS = 60  # regions with more words than this and few strokes are text boxes


def _is_decoration(d: dict, r: pymupdf.Rect, page: pymupdf.Page) -> bool:
    """Designed textbooks draw sidebars, banners, panels and boxed text as shapes. Diagrams are mostly STROKED
    paths (lines, arcs, table grids); decoration is FILLED rectangles; tiny filled paths are glyph outlines/icons."""
    page_area = page.rect.width * page.rect.height
    area = r.width * r.height
    stroked = "s" in (d.get("type") or "")
    kinds = {it[0] for it in d.get("items", [])}
    if (r.height < 3 and r.width > 0.6 * page.rect.width) or (r.width < 3 and r.height > 0.6 * page.rect.height):
        return True  # page-wide rule
    if area > 0.6 * page_area:
        return True  # background / frame
    if not stroked:
        if kinds <= {"re", "qu"}:
            return True  # filled box / panel / banner
        if area > 0.05 * page_area:
            return True  # large filled background shape
        if min(r.width, r.height) < 12:
            return True  # glyph outlines, bullets, small icons
    return False


# Section banners / widgets used by the ministry book design (extend per publisher).
BANNER_PHRASES = ("learn!", "creative thinking", "analysis and subjects integration", "how well do you understand",
                  "quick revision", "set concept", "lesson assessment", "unit assessment", "get ready",
                  "think & discuss", "diversified strategies", "practical activity", "collaborative activity")


def _is_layout_element(page: pymupdf.Page, c: pymupdf.Rect, words: list, stroked_parts: list[pymupdf.Rect],
                       raster_rects: list[pymupdf.Rect] | None = None) -> bool:
    """True for page-number tabs, banners, rating widgets, icons and boxed text — not figures."""
    inside = [w[4] for w in words if c.contains(pymupdf.Rect(w[:4]))]
    n_words = len(inside)
    n_strokes = sum(1 for sp in stroked_parts if c.intersects(sp))
    text = " ".join(inside).lower()
    on_edge = c.x0 < 8 or c.x1 > page.rect.width - 8
    numeric = sum(1 for w in inside if re.fullmatch(r"[-–−]?\d+([.,]\d+)?[°˚%]?", w))
    has_raster = any(c.intersects(r) for r in (raster_rects or []))
    roman = sum(1 for w in inside if re.fullmatch(r"[ivxlc]+", w))
    if on_edge and n_words <= 2 and numeric + roman == n_words and c.width * c.height < 0.05 * page.rect.width * page.rect.height:
        return True  # page-number tab
    if "how well do you understand" in text:
        return True  # self-rating widget
    if any(text.startswith(b) for b in BANNER_PHRASES) and n_strokes <= 2:
        return True  # section banner
    if n_words == 0 and n_strokes == 0 and max(c.width, c.height) < 100:
        return True  # icon
    if n_strokes == 0 and not has_raster and numeric < 3:
        return True  # text callout or heading: no drawn lines, no picture, no numbers
    if n_words > 25 and n_strokes < 0.25 * n_words and numeric < 0.5 * n_words:
        return True  # boxed text (tables are kept: mostly numbers)
    return False


def find_figure_regions(page: pymupdf.Page, min_pt: float) -> list[pymupdf.Rect]:
    page_area = page.rect.width * page.rect.height
    regions: list[pymupdf.Rect] = []
    raster_rects: list[pymupdf.Rect] = []
    # 1) raster images (not page backgrounds or covers)
    for img in page.get_images(full=True):
        for r in page.get_image_rects(img[0]):
            if r.width >= min_pt and r.height >= min_pt and r.width * r.height <= MAX_FIGURE_PAGE_SHARE * page_area:
                regions.append(pymupdf.Rect(r))
                raster_rects.append(pymupdf.Rect(r))
    # 2) vector diagrams: keep stroked paths and mid-size filled shapes (pie slices), drop decoration
    parts: list[pymupdf.Rect] = []
    stroked_parts: list[pymupdf.Rect] = []
    for d in page.get_drawings():
        r = _drawing_bounds(d)
        if _is_decoration(d, r, page):
            continue
        r = r if not r.is_empty else pymupdf.Rect(r.x0 - 1, r.y0 - 1, r.x1 + 1, r.y1 + 1)
        parts.append(r)
        if "s" in (d.get("type") or ""):
            stroked_parts.append(r)
    for c in _cluster(parts):
        if c.width >= min_pt and c.height >= min_pt * 0.6:
            regions.append(c)
    regions = _cluster(regions, gap=4)
    words = page.get_text("words")
    out: list[pymupdf.Rect] = []
    pad = 6
    for r in regions:
        r = _absorb_labels(page, r)
        c = pymupdf.Rect(r.x0 - pad, r.y0 - pad, r.x1 + pad, r.y1 + pad) & page.rect
        if c.is_empty or c.width < min_pt * 0.5 or c.height < min_pt * 0.3:
            continue  # clipped away by the page edge
        if c.width * c.height > MAX_FIGURE_PAGE_SHARE * page_area:
            continue  # a page layout, not a figure
        if _is_layout_element(page, c, words, stroked_parts, raster_rects):
            continue
        out.append(c)
    return out


def assign_lessons_by_pages(cfg: IngestConfig, texts: dict[int, str]) -> tuple[dict[int, str] | None, str]:
    """Map every PDF page (1-based) to a lesson ref using the printed start pages from the contents page.

    The offset between printed and PDF page numbers is found from the lesson headings that WERE detected: each
    detected heading votes for (pdf_page - printed_page). The most common offset wins; it needs at least two
    agreeing votes, otherwise we fall back to heading-by-heading assignment.
    """
    if not cfg.lesson_pages:
        return None, "headings"
    votes: Counter = Counter()
    for pno, text in texts.items():
        hs = find_lesson_headings(text.splitlines())
        if len({(u, l) for _, u, l, _ in hs}) != 1:
            continue  # none, or an overview page listing several lessons
        _, u, l, _ = hs[0]
        ref = _lesson_ref(cfg, u, l)
        if ref in cfg.lesson_pages:
            votes[(pno + 1) - cfg.lesson_pages[ref]] += 1
    if votes and votes.most_common(1)[0][1] >= 2:
        offset, n = votes.most_common(1)[0]
        how = f"toc_pages(offset={offset}, votes={n}/{sum(votes.values())})"
    elif cfg.page_offset is not None:
        offset, how = cfg.page_offset, f"toc_pages(offset={cfg.page_offset}, manual)"
    else:
        return None, "headings"
    starts = sorted((pg + offset, ref) for ref, pg in cfg.lesson_pages.items())
    mapping: dict[int, str] = {}
    for p in texts:
        current = None
        for start, ref in starts:
            if p + 1 >= start:
                current = ref
        if current:
            mapping[p + 1] = current
    return mapping, how


def ingest_pdf(path: Path, cfg: IngestConfig, figures_dir: Path,
               captioner: Captioner | None = None) -> list[Chunk]:
    captioner = captioner or ContextCaptioner()
    figures_dir.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(path)
    chunks: list[Chunk] = []
    lesson: tuple[str, str] | None = None  # (ref, title)
    skipped: list[dict] = []
    ocr_pages = 0
    buf: list[tuple[int, str]] = []  # (page, text) for the current lesson

    def objective_for(ref: str | None) -> list[str]:
        if not (ref and cfg.objective_prefix):
            return []
        u, l = ref.split("-")[-2:]
        return [f"{cfg.objective_prefix}-{u}-{l}"]

    def flush():
        if not buf:
            return
        ref, title = lesson if lesson else (None, None)
        text = "\n\n".join(t for _, t in buf)
        for i, part in enumerate(chunk_paragraphs(text)):
            chunks.append(Chunk(
                id=f"{cfg.doc_id}:{ref or 'front'}:p{buf[0][0]}:c{i}", doc_id=cfg.doc_id, source_title=cfg.title,
                kind="text", text=(f"{title}\n{part}" if title else part), rights=cfg.rights,
                content_version=cfg.content_version, objective_ids=objective_for(ref), lesson_ref=ref,
                page=buf[0][0], meta={"lesson_title": title}))
        buf.clear()

    n_pages = min(len(doc), cfg.max_pages or len(doc))
    texts: dict[int, tuple[str, bool]] = {}
    for pno in range(n_pages):
        texts[pno] = page_text(doc[pno], cfg)
    page_lesson, assign_info = assign_lessons_by_pages(cfg, {p: t for p, (t, _) in texts.items()})
    for pno in range(n_pages):
        page = doc[pno]
        page_no = pno + 1
        text, used_ocr = texts[pno]
        ocr_pages += used_ocr
        lines = text.splitlines()
        if page_lesson is not None:
            # lesson boundaries come from the book's contents page (robust to OCR-scrambled headings)
            new = page_lesson.get(page_no)
            if new != (lesson[0] if lesson else None):
                flush()
                lesson = (new, (cfg.lesson_titles or {}).get(new, new)) if new else None
            headings = []
        else:
            headings = find_lesson_headings(lines)
        if len({(u, l) for _, u, l, _ in headings}) > 1:
            # unit opener / table of contents: lists several lessons -> belongs to no single lesson
            flush()
            lesson = None
            headings = []
        start_at = {idx: (u, l, title) for idx, u, l, title in headings}
        for idx, line in enumerate(lines):
            if idx in start_at:
                u, l, title = start_at[idx]
                flush()
                ref = _lesson_ref(cfg, u, l)
                lesson = (ref, (cfg.lesson_titles or {}).get(ref, title))
            if line.strip():
                if buf and buf[-1][0] == page_no:
                    buf[-1] = (page_no, buf[-1][1] + "\n" + line)
                else:
                    buf.append((page_no, line))
        # figures on this page belong to the current lesson
        for fi, rect in enumerate(find_figure_regions(page, cfg.min_figure_pt)):
            try:
                pix = page.get_pixmap(clip=rect, dpi=cfg.dpi)
                png = pix.tobytes("png")
            except Exception as exc:  # noqa: BLE001 — one bad figure must not stop a book
                skipped.append({"page": page_no, "bbox": [round(v, 1) for v in rect], "error": str(exc)[:120]})
                continue
            digest = hashlib.sha1(png).hexdigest()[:10]
            fname = f"{cfg.doc_id}_p{page_no}_f{fi}_{digest}.png"
            (figures_dir / fname).write_bytes(png)
            around = pymupdf.Rect(rect.x0 - 40, rect.y0 - 60, rect.x1 + 40, rect.y1 + 60) & page.rect
            context = page.get_text("text", clip=around)
            ref, title = lesson if lesson else (None, None)
            img_rects = [pymupdf.Rect(r) for img in page.get_images(full=True) for r in page.get_image_rects(img[0])]
            raster_share = sum((rect & r).width * (rect & r).height for r in img_rects if rect.intersects(r)) / max(
                rect.width * rect.height, 1)
            figure_type = "photo" if raster_share > 0.5 else "diagram"
            caption = captioner.caption(png, context, title)
            caption = f"{'Photo' if figure_type == 'photo' else 'Diagram'}. {caption}"
            chunks.append(Chunk(
                id=f"{cfg.doc_id}:p{page_no}:f{fi}", doc_id=cfg.doc_id, source_title=cfg.title, kind="figure",
                text=caption, rights=cfg.rights, content_version=cfg.content_version,
                objective_ids=objective_for(ref), lesson_ref=ref, page=page_no, figure_path=fname,
                meta={"bbox": [round(v, 1) for v in rect], "captioner": captioner.name, "lesson_title": title,
                      "figure_type": figure_type,
                      "width_px": pix.width, "height_px": pix.height}))
    flush()
    for c in chunks:
        c.meta["lesson_assignment"] = assign_info
    if ocr_pages:
        log.warning("%s: OCR used on %d of %d pages", cfg.doc_id, ocr_pages, n_pages)
        for c in chunks:
            c.meta["ocr"] = True
    if skipped:
        log.warning("%s: skipped %d figure(s) that could not be rendered: %s", cfg.doc_id, len(skipped), skipped[:3])
    return chunks
