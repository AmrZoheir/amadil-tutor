from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import homework_resolver, items, pipeline, require_student_with_consent, store
from app.billing.plans import check_free_plan
from app.content.repository import ItemRepository
from app.content.schema import StudentSafeItem
from app.homework.offbank import HomeworkResolver
from app.store.memory import MemoryStore
from app.tutor.moves import Mode, Origin
from app.tutor.pipeline import TutorPipeline, result_dict
from app.tutor.state import SessionState

router = APIRouter(prefix="/v1", tags=["learning"])


class SessionIn(BaseModel):
    student_id: str
    mode: Mode = Mode.MISSION
    origin: Origin = Origin.VOLUNTARY
    item_id: str | None = None


class TurnIn(BaseModel):
    session_id: str
    message: str = ""


class HomeworkIn(BaseModel):
    student_id: str
    text: str
    source: str = "typed"  # typed | photo (photo/OCR is P1, behind a feature flag)


@router.get("/content/items")
def list_items(repo: ItemRepository = Depends(items)) -> list[StudentSafeItem]:
    return [StudentSafeItem.from_item(i) for i in repo.all()]


def _start(s: MemoryStore, p: TutorPipeline, student_id: str, item_id: str, mode: Mode, origin: Origin) -> dict:
    st = s.students[student_id]
    state = SessionState(student_id=st.id, research_id=st.research_id, item_id=item_id, mode=mode, origin=origin)
    s.sessions[state.id] = state
    first = p.next_step(state, None)
    item = p.items.get(item_id)
    return {"session_id": state.id, "item": StudentSafeItem.from_item(item).model_dump(), "turn": result_dict(first)}


@router.post("/sessions")
def start_session(body: SessionIn, s: MemoryStore = Depends(store), p: TutorPipeline = Depends(pipeline),
                  repo: ItemRepository = Depends(items)) -> dict:
    st = require_student_with_consent(s, body.student_id)
    limit = check_free_plan(s, st.family_id, st.id, None)
    if not limit.allowed:
        raise HTTPException(402, limit.reason)
    item_id = body.item_id or _next_item(s, repo, st.id)
    if repo.get(item_id) is None:
        raise HTTPException(404, "item not found")
    return _start(s, p, st.id, item_id, body.mode, body.origin)


@router.post("/tutor/next-step")
def next_step(body: TurnIn, s: MemoryStore = Depends(store), p: TutorPipeline = Depends(pipeline)) -> dict:
    state = s.sessions.get(body.session_id)
    if state is None:
        raise HTTPException(404, "session not found")
    require_student_with_consent(s, state.student_id)
    return result_dict(p.next_step(state, body.message))


@router.post("/homework")
def homework(body: HomeworkIn, s: MemoryStore = Depends(store), p: TutorPipeline = Depends(pipeline),
             r: HomeworkResolver = Depends(homework_resolver)) -> dict:
    st = require_student_with_consent(s, body.student_id)
    res = r.resolve(body.text, st.research_id)
    s.log("homework", student_id=st.id, source=body.source, parsed_text=body.text, verified=res.verified,
          off_bank=res.off_bank)
    if not res.verified:
        s.log("review_flags", source="offbank_unverified", ref=st.id, note=body.text)
        return {"verified": False, "message": res.message, "session": None}
    return {"verified": True, "message": res.message,
            "session": _start(s, p, st.id, res.item_id, Mode.HOMEWORK, Origin.HOMEWORK)}


@router.get("/students/{student_id}/map")
def mastery_map(student_id: str, s: MemoryStore = Depends(store), repo: ItemRepository = Depends(items)) -> dict:
    require_student_with_consent(s, student_id)
    objectives = sorted({i.objective_id for i in repo.all()})
    out = []
    for obj in objectives:
        rec = s.mastery.get((student_id, obj))
        out.append({"objective_id": obj, "p_mastery": rec.p_mastery if rec else None,
                    "evidence_count": rec.evidence_count if rec else 0})
    return {"student_id": student_id, "objectives": out}


@router.get("/students/{student_id}/plan")
def weekly_plan(student_id: str) -> dict:
    raise HTTPException(501, "TODO: tutor-driven weekly plan from mastery map + student calendar (§6)")


def _next_item(s: MemoryStore, repo: ItemRepository, student_id: str) -> str:
    """Skeleton picker: first unsolved item. TODO: plan-driven selection with spaced review."""
    solved = {a["item_id"] for a in s.attempts if a["student_id"] == student_id and a["correct"]}
    for item in repo.all():
        if item.find_the_error is None and item.id not in solved:
            return item.id
    return repo.all()[0].id
