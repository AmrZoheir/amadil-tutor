def test_item_diagram_endpoint(client):
    r = client.get("/v1/items/ang-001/diagram.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "115" not in r.text  # the figure never prints the answer
    assert client.get("/v1/items/lin-001/diagram.svg").status_code == 404


def test_student_safe_item_flags_diagram(client):
    items = {i["id"]: i for i in client.get("/v1/content/items").json()}
    assert items["ang-001"]["has_diagram"] and not items["lin-001"]["has_diagram"]


def test_figure_endpoint_serves_student_facing_diagram(client):
    hits = client.get("/v1/rag/search", params={"q": "alternate angles Z shape"}).json()
    fig = next(h for h in hits if h["figure_url"])
    r = client.get(fig["figure_url"])
    assert r.status_code == 200 and "<svg" in r.text


def test_rag_search_requires_content_role(client):
    r = client.get("/v1/rag/search", params={"q": "angles"}, headers={"x-dev-role": "student"})
    assert r.status_code == 403


def test_teaching_moves_use_retrieval_and_show_safe_figures(client, student):
    from app.store.memory import get_store

    s = client.post("/v1/sessions", json={"student_id": student["student_id"], "item_id": "ang-001"}).json()
    sid = s["session_id"]
    turns = [client.post("/v1/tutor/next-step", json={"session_id": sid, "message": m}).json()
             for m in ["idk", "idk", "no idea", "40", "50", "30", "no idea"]]
    moves = [t["move"] for t in turns]
    assert "worked_similar_example" in moves or "simpler_subproblem" in moves
    # retrieval provenance is logged on teaching moves, and never includes this item's own example/diagram
    events = [e for e in get_store().events if e.get("session_id") == sid and e.get("retrieval")]
    assert events
    ids = {r["chunk_id"] for e in events for r in e["retrieval"]}
    assert not any(i.startswith("item:ang-001:") for i in ids)
    # any figure shown is student-facing and never contains the answer
    for t in turns:
        for f in t["figures"]:
            assert "115" not in f["caption"]
            assert client.get(f["url"]).status_code == 200
    assert all("115" not in t["reply"] for t in turns if t["move"] != "confirm_and_reflect")
