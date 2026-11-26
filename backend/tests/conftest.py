import pytest
from fastapi.testclient import TestClient

from app.content.repository import get_item_repository
from app.store import memory


@pytest.fixture(autouse=True)
def _fresh_store():
    memory.reset_store()
    get_item_repository.cache_clear()
    from app.rag.retriever import get_retriever
    get_retriever.cache_clear()
    yield


@pytest.fixture
def client():
    from app.main import app
    return TestClient(app)


@pytest.fixture
def items():
    return get_item_repository()


@pytest.fixture
def student(client):
    fam = client.post("/v1/families", json={"parent_name": "Test Parent", "email": "p@example.com"}).json()
    client.post(f"/v1/families/{fam['id']}/consent", json={"granted": True})
    st = client.post("/v1/students", json={"family_id": fam["id"], "display_name": "Student A"}).json()
    return {"family_id": fam["id"], "student_id": st["id"]}
