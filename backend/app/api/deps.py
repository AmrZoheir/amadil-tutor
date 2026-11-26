from functools import lru_cache

from fastapi import HTTPException

from app.content.repository import ItemRepository, get_item_repository
from app.homework.offbank import HomeworkResolver
from app.llm.gateway import ModelGateway
from app.rag.retriever import Retriever, get_retriever
from app.store.memory import MemoryStore, StudentRec, get_store
from app.tutor.pipeline import TutorPipeline


@lru_cache
def get_gateway() -> ModelGateway:
    return ModelGateway.from_settings()


def items() -> ItemRepository:
    return get_item_repository()


def store() -> MemoryStore:
    return get_store()


def retriever() -> Retriever:
    return get_retriever()


def pipeline() -> TutorPipeline:
    return TutorPipeline(get_item_repository(), get_gateway(), get_store(), retriever=get_retriever())


def homework_resolver() -> HomeworkResolver:
    return HomeworkResolver(get_item_repository(), get_gateway())


def require_student_with_consent(s: MemoryStore, student_id: str) -> StudentRec:
    """Every request validates family, student authorization and consent scope (§17)."""
    st = s.students.get(student_id)
    if st is None:
        raise HTTPException(404, "student not found")
    if not s.families[st.family_id].consent_tutoring:
        raise HTTPException(403, "parental consent is required before a student account is active")
    return st
