"""Index our own (student-facing) content: teacher explanations with embedded diagrams, worked examples, item
diagrams. Source PDFs are handled by pdf_ingest.py."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

from app.content.repository import ItemRepository
from app.diagrams import describe, parse_spec, validate
from app.rag.schema import Chunk
from app.rag.text import chunk_paragraphs

_FRONT = re.compile(r"^---\n(.*?)\n---\n", re.S)
_DIAGRAM = re.compile(r"```diagram\n(.*?)```", re.S)


def _parse_markdown(path: Path) -> list[Chunk]:
    raw = path.read_text(encoding="utf-8")
    m = _FRONT.match(raw)
    meta = yaml.safe_load(m.group(1)) if m else {}
    body = raw[m.end():] if m else raw
    doc_id = meta.get("doc_id", path.stem)
    common = dict(doc_id=doc_id, source_title=meta.get("title", path.stem), rights=meta.get("rights", "student_facing"),
                  content_version=str(meta.get("content_version", "draft")),
                  objective_ids=list(meta.get("objective_ids", [])), lesson_ref=meta.get("lesson_ref"))
    chunks: list[Chunk] = []
    sections = re.split(r"(?m)^## +", body)
    for si, sec in enumerate(s for s in sections if s.strip()):
        title, _, text = sec.partition("\n")
        for di, dm in enumerate(_DIAGRAM.finditer(text)):
            spec_raw = yaml.safe_load(dm.group(1))
            caption = spec_raw.pop("caption", None)
            spec = parse_spec(spec_raw)
            errs = validate(spec)
            if errs:
                raise ValueError(f"{path.name} §{title.strip()}: invalid diagram: {errs}")
            desc = describe(spec)
            chunks.append(Chunk(id=f"{doc_id}:s{si}:d{di}", kind="diagram",
                                text=f"{title.strip()} — diagram. {caption + ' ' if caption else ''}{desc}",
                                meta={"diagram_spec": spec_raw, "caption": caption or desc, "section": title.strip()},
                                **common))
        prose = _DIAGRAM.sub("", text).strip()
        for ci, part in enumerate(chunk_paragraphs(prose)):
            chunks.append(Chunk(id=f"{doc_id}:s{si}:c{ci}", kind="explanation", text=f"{title.strip()}\n{part}",
                                meta={"section": title.strip()}, **common))
    return chunks


def _item_chunks(repo: ItemRepository) -> list[Chunk]:
    chunks: list[Chunk] = []
    for it in repo.all():
        common = dict(doc_id=f"item:{it.id}", source_title=f"Item {it.id}", rights="student_facing",
                      content_version=it.review_status, objective_ids=[it.objective_id], lesson_ref=it.lesson_ref)
        if it.similar_example:
            ex = it.similar_example
            chunks.append(Chunk(id=f"item:{it.id}:example", kind="worked_example",
                                text=f"Worked example: {ex.problem}. " + " ".join(ex.steps),
                                meta={"item_id": it.id}, **common))
        if it.diagram:
            spec = parse_spec(it.diagram)
            chunks.append(Chunk(id=f"item:{it.id}:diagram", kind="diagram",
                                text=f"Diagram for the problem: {it.problem} {describe(spec)}",
                                meta={"diagram_spec": it.diagram, "caption": describe(spec), "item_id": it.id},
                                **common))
    return chunks


def build_content_chunks(content_root: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for md in sorted((content_root / "explanations").glob("*.md")):
        chunks += _parse_markdown(md)
    chunks += _item_chunks(ItemRepository.from_dir(content_root / "items"))
    return chunks
