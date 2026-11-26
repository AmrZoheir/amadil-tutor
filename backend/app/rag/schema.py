from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Rights = Literal["student_facing", "reference_only"]
Kind = Literal["text", "explanation", "worked_example", "figure", "diagram"]
# figure  = image cropped from a source document (PNG at figure_path)
# diagram = our structured diagram (meta["diagram_spec"]), rendered to SVG on demand


class Chunk(BaseModel):
    id: str
    doc_id: str
    source_title: str
    kind: Kind
    text: str  # what gets embedded and what the tutor reads (figure chunks: caption + nearby text)
    rights: Rights
    content_version: str = "draft"
    objective_ids: list[str] = Field(default_factory=list)
    lesson_ref: str | None = None  # e.g. "t1-2-2"
    page: int | None = None
    figure_path: str | None = None  # relative to the figures dir
    meta: dict = Field(default_factory=dict)

    @property
    def is_visual(self) -> bool:
        return self.kind in ("figure", "diagram")


class Hit(BaseModel):
    chunk: Chunk
    score: float
    vector_rank: int | None = None
    keyword_rank: int | None = None

    def provenance(self) -> dict:
        c = self.chunk
        return {"chunk_id": c.id, "doc_id": c.doc_id, "page": c.page, "lesson_ref": c.lesson_ref,
                "content_version": c.content_version, "kind": c.kind, "score": round(self.score, 4)}
