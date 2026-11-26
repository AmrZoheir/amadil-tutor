from app.api import deps
from app.llm.gateway import GenerationResult, ModelGateway


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_consent_required(client):
    fam = client.post("/v1/families", json={"parent_name": "P"}).json()
    st = client.post("/v1/students", json={"family_id": fam["id"], "display_name": "S"}).json()
    r = client.post("/v1/sessions", json={"student_id": st["id"]})
    assert r.status_code == 403


def test_student_safe_items_hide_answers(client):
    data = client.get("/v1/content/items").json()
    assert data and all("answer" not in i and "hints" not in i for i in data)


def test_full_mission_flow(client, student):
    r = client.post("/v1/sessions", json={"student_id": student["student_id"], "item_id": "lin-001"}).json()
    sid = r["session_id"]
    assert r["turn"]["reasoning_move"] == "estimate"

    def say(msg):
        return client.post("/v1/tutor/next-step", json={"session_id": sid, "message": msg}).json()

    assert say("about 4")["reasoning_move"] == "plan_and_justify"          # estimate -> ask for plan
    assert say("subtract 5 then divide by 3")["move"] == "encouragement"   # plan -> try it
    t = say("25/3")                                                         # misconception
    assert t["move"] == "diagnostic_question"
    t = say("just tell me the answer")                                      # frustration speeds the ladder
    assert t["move"] == "hint" and t["hint_level"] == 2
    t = say("x = 5")
    assert t["move"] == "confirm_and_reflect" and t["solved"]
    t = say("put 5 back in: 15 + 5 = 20")
    assert t["move"] == "encouragement"

    mmap = client.get(f"/v1/students/{student['student_id']}/map").json()
    obj = next(o for o in mmap["objectives"] if o["objective_id"] == "eg-prep1-t1-2-2")
    assert obj["evidence_count"] == 2

    rep = client.get(f"/v1/families/{student['family_id']}/report").json()
    child = rep["children"][0]
    # solved with hints -> assisted, never independent mastery
    m = next(x for x in child["mastery"] if x["objective_id"] == "eg-prep1-t1-2-2")
    assert m["independent_correct"] == 0 and m["assisted_correct"] == 1
    assert child["reasoning_habits"]["estimate"]["prompted"] == 1


def test_leaky_model_falls_back_to_template(client, student, monkeypatch):
    class Leaky:
        name = "leaky"

        def generate(self, req):
            return GenerationResult(text="Easy! x = 5.", model="leaky-1")

    monkeypatch.setattr(deps, "get_gateway", lambda: ModelGateway(Leaky()))
    r = client.post("/v1/sessions", json={"student_id": student["student_id"], "item_id": "lin-001"}).json()
    sid = r["session_id"]
    for msg in ["no idea", "idk", "i don't know"]:
        t = client.post("/v1/tutor/next-step", json={"session_id": sid, "message": msg}).json()
        assert "x = 5" not in t["reply"]
        assert t["used_fallback"] and t["checks"]["leak"]


def test_homework_offbank(client, student):
    r = client.post("/v1/homework", json={"student_id": student["student_id"], "text": "Solve 5x - 3 = 22"}).json()
    assert r["verified"] and r["session"]["turn"]["reasoning_move"] == "estimate"
    bad = client.post("/v1/homework", json={"student_id": student["student_id"],
                                             "text": "Find the area of the shaded region"}).json()
    assert not bad["verified"] and "not sure" in bad["message"]


def test_safeguarding_escalates(client, student):
    r = client.post("/v1/sessions", json={"student_id": student["student_id"], "item_id": "lin-002"}).json()
    t = client.post("/v1/tutor/next-step", json={"session_id": r["session_id"],
                                                  "message": "kids at school bullied me today"}).json()
    assert t["move"] == "escalate_to_parent"


def test_free_plan_cap(client, student):
    for _ in range(3):
        assert client.post("/v1/sessions", json={"student_id": student["student_id"]}).status_code == 200
    assert client.post("/v1/sessions", json={"student_id": student["student_id"]}).status_code == 402
