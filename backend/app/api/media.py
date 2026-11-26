"""Diagrams, figures and the authoring search endpoint."""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response

from app.api.deps import items, retriever
from app.content.repository import ItemRepository
from app.core.config import get_settings
from app.core.security import Principal, current_principal
from app.diagrams import parse_spec, render_svg
from app.rag.retriever import Retriever

router = APIRouter(prefix="/v1", tags=["media"])
SVG = "image/svg+xml"
CACHE = {"Cache-Control": "public, max-age=3600"}


@router.get("/items/{item_id}/diagram.svg")
def item_diagram(item_id: str, repo: ItemRepository = Depends(items)) -> Response:
    item = repo.get(item_id)
    if item is None or item.diagram is None:
        raise HTTPException(404, "no diagram for this item")
    return Response(render_svg(parse_spec(item.diagram), title=f"Figure for {item.id}"), media_type=SVG,
                    headers=CACHE)


@router.get("/figures/{chunk_id}")
def figure(chunk_id: str, r: Retriever = Depends(retriever)):
    """Serve a figure or diagram from the RAG index — student-facing content only (§8)."""
    c = r.get(chunk_id)
    if c is None or not c.is_visual:
        raise HTTPException(404, "figure not found")
    if c.rights != "student_facing":
        raise HTTPException(403, "reference-only material is not shown to students")
    if c.kind == "diagram":
        return Response(render_svg(parse_spec(c.meta["diagram_spec"]), title=c.meta.get("caption", "diagram")),
                        media_type=SVG, headers=CACHE)
    path = (get_settings().rag_figures_dir / (c.figure_path or "")).resolve()
    if not path.is_file() or get_settings().rag_figures_dir.resolve() not in path.parents:
        raise HTTPException(404, "figure file missing")
    return FileResponse(Path(path), media_type="image/png", headers=CACHE)


@router.get("/rag/search")
def rag_search(q: str, audience: str = Query("tutor", pattern="^(tutor|student|author)$"),
               objective: str | None = None, k: int = 5, r: Retriever = Depends(retriever),
               who: Principal = Depends(current_principal)) -> list[dict]:
    """Authoring / debugging tool. TODO(auth): restrict to reviewer and dev roles."""
    if who.role not in ("dev", "reviewer"):
        raise HTTPException(403, "content team only")
    hits = r.retrieve(q, audience=audience, objective_ids=[objective] if objective else None, k=k)  # type: ignore[arg-type]
    return [{**h.provenance(), "text": h.chunk.text[:600], "rights": h.chunk.rights,
             "figure_url": f"/v1/figures/{h.chunk.id}" if h.chunk.is_visual else None} for h in hits]
