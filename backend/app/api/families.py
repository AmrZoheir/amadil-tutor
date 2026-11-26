from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import items, store
from app.content.repository import ItemRepository
from app.reports.weekly import build_weekly_report
from app.store.memory import FamilyRec, MemoryStore, StudentRec

router = APIRouter(prefix="/v1", tags=["families"])


class FamilyIn(BaseModel):
    parent_name: str
    email: str | None = None
    phone: str | None = None
    language: str = "ar"


class ConsentIn(BaseModel):
    scope: str = "tutoring"
    granted: bool
    policy_version: str = "draft-0"


class StudentIn(BaseModel):
    family_id: str
    display_name: str
    grade: str = "prep1"


class SettingsIn(BaseModel):
    study_window: dict | None = None
    subject_limits: dict | None = None
    arabic_clarification: bool | None = None


@router.post("/families")
def create_family(body: FamilyIn, s: MemoryStore = Depends(store)) -> dict:
    fam = FamilyRec(parent_name=body.parent_name, email=body.email, phone=body.phone, language=body.language)
    s.families[fam.id] = fam
    return {"id": fam.id, "plan": fam.plan, "consent_tutoring": fam.consent_tutoring}


@router.post("/families/{family_id}/consent")
def set_consent(family_id: str, body: ConsentIn, s: MemoryStore = Depends(store)) -> dict:
    fam = s.families.get(family_id) or _404()
    if body.scope == "tutoring":
        fam.consent_tutoring = body.granted
    # TODO: persist Consent row with policy_version + AuditEvent
    return {"family_id": family_id, "scope": body.scope, "granted": body.granted}


@router.post("/students")
def create_student(body: StudentIn, s: MemoryStore = Depends(store)) -> dict:
    if body.family_id not in s.families:
        _404()
    st = StudentRec(family_id=body.family_id, display_name=body.display_name, grade=body.grade)
    s.students[st.id] = st
    return {"id": st.id, "family_id": st.family_id, "grade": st.grade}


@router.get("/families/{family_id}/report")
def weekly_report(family_id: str, s: MemoryStore = Depends(store), repo: ItemRepository = Depends(items)) -> dict:
    if family_id not in s.families:
        _404()
    return build_weekly_report(s, repo, family_id)


@router.put("/families/{family_id}/settings")
def update_settings(family_id: str, body: SettingsIn) -> dict:
    raise HTTPException(501, "TODO: tutor_settings persistence (study window, limits, notifications)")


@router.post("/subscriptions")
def create_subscription() -> dict:
    raise HTTPException(501, "TODO: payment gateway not chosen yet (see app/billing/plans.py)")


def _404():
    raise HTTPException(404, "not found")
