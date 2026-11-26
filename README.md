# AMADIL Tutor

A guide-never-answer AI maths tutor for Egyptian English-stream preparatory students, sold direct to families.
This is the **skeleton** for *Technical Plan v3 (Direct-to-Family)*: every major component from the plan exists
and runs end to end, with clear `TODO`s where real work (content, legal, payments, safety design) is still needed.

**Full system document:** [docs/AI_TUTOR.md](docs/AI_TUTOR.md)

```
student message
   │
   ▼
1 assemble context ─► 2 choose move (deterministic policy) ─► 3 generate (LLM writes ONE move)
                                                                   │
              5 respond + log event ◄─ 4 check (SymPy, answer-leak, scope) ─┘  fail → regenerate → safe template
```

## Quick start (Windows, no Docker, no API key)

```powershell
cd C:\Users\amrzo\workspace\amadil-tutor
.\scripts\dev.ps1            # creates backend venv, installs, runs tests, starts API :8000 and web :3000
```

Or by hand:

```powershell
# backend
cd backend
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
pytest                                   # 79 tests (incl. simulated students)
uvicorn app.main:app --reload            # http://localhost:8000/docs

# frontend (new terminal)
cd frontend
npm install
npm run dev                              # http://localhost:3000/student  and  /parent

# evals (repo root)
python evals\run_evals.py                # 5 scenarios; add to CI for every prompt/model change
python evals\simulate_students.py        # 8 simulated students x every item; --show all for transcripts
```

With Docker: `docker compose up --build` (Postgres + pgvector, API, web).

The default model provider is `fake`: it returns the reviewed template for each move, so the whole flow works
with no key. Set `TUTOR_LLM_PROVIDER=anthropic` and `TUTOR_ANTHROPIC_API_KEY` in `backend/.env` to use a real
model — every reply still passes the leak check and SymPy check, and falls back to the template if it fails.

## Layout

| Path | Plan § | What it is |
| --- | --- | --- |
| `backend/app/tutor/policy.py` | 4.3 | Deterministic move policy: estimate → plan → attempt → hint ladder (1–4) → simpler step → worked *similar* example; frustration speeds the ladder |
| `backend/app/tutor/pipeline.py` | 4.3 | The five-step turn pipeline, attempt logging, mastery update, reasoning observations |
| `backend/app/tutor/checks.py` | 4.3 | Answer-leak check, false-arithmetic check (scope check TODO) |
| `backend/app/verify/sympy_verifier.py` | 4.1 | Answer equivalence, single-variable solving, numeric claim checking |
| `backend/app/homework/offbank.py` | 3.3 | Off-bank homework: bank match → symbolic + model solve → agree or say "not sure" and flag |
| `backend/app/llm/gateway.py` | 4.1, 12 | Thin provider gateway with fallback; pseudonymous IDs only |
| `backend/app/safeguarding/protocol.py` | 12 | **Placeholder** wellbeing hook — to be designed with a child-safety expert and counsel |
| `backend/app/reports/weekly.py` | 7 | Parent report with evidence counts; hint-assisted ≠ mastery; prompted vs unprompted habits |
| `backend/app/billing/plans.py` | 11 | Free-plan cap (config), payment gateway interface |
| `backend/app/db/models.py` | 9 | Full Postgres schema incl. pgvector, job queue, safeguarding events |
| `backend/app/store/memory.py` | — | In-memory store the API runs on today; swap for Postgres repos module by module |
| `backend/app/rag/` | 8 | Retrieval: chunking, embeddings, hybrid store, rights-aware retriever, PDF + figure ingestion, CLI |
| `backend/app/diagrams/` | 4.1, 8 | Structured diagrams → SVG + text description + geometry validation |
| `content/curriculum/eg_prep1.yaml` | 1, 8 | Official Prep 1 Term 1 lesson list → objective ids |
| `content/items/*.yaml` | 8 | Item bank format. **Sample items are placeholders**, not teacher-written or reviewed |
| `evals/` | 10 | Scenario replays: leakage, policy adherence, reasoning prompts, safety |
| `frontend/app/student` | 4.1, 6 | Student portal (English): pick a mission, homework help, chat |
| `frontend/app/parent` | 7 | Parent portal (Arabic, RTL): weekly report, mastery with evidence, reasoning habits |

## RAG: curriculum retrieval with diagrams (§8)

```
content/explanations/*.md  ─┐  teacher notes + ```diagram blocks      student_facing
content/items/*.yaml       ─┼─ worked examples + item diagrams         student_facing
content/sources/*.pdf      ─┘  ministry books: text by lesson +        reference_only
                               figures (embedded images AND vector drawings, cropped with their labels)
        │
        ▼  chunk → caption figures → embed → hybrid index (vector + BM25, reciprocal-rank fusion)
content/rag_index/  (dev)   or   rag_chunks table + pgvector (prod)
        │
        ▼  Retriever(audience=tutor|student|author)  ← rights filter enforced here
tutor turn: hints ≥2, simpler step, worked example, diagnostic → "APPROVED EXPLANATIONS" in the prompt,
            + one student-facing figure on example/simpler-step moves (leak-checked), provenance logged
```

**Two kinds of visuals**
- **Structured diagrams** (`app/diagrams/`): number line, parallel lines + transversal, triangle, coordinate grid,
  pie chart. Authored as YAML specs, rendered to SVG, described in words for the model, and **validated**:
  every printed value must match the geometry, and if the figure determines `x`, it must equal the item's answer
  key. A wrong answer key fails at load time.
- **Extracted figures** from source PDFs (`app/rag/pdf_ingest.py`), captioned by nearby text (offline) or a
  vision model (`TUTOR_RAG_CAPTIONER=anthropic`).

**Rights (matches the content strategy):** ministry books are `reference_only`. They're indexed for authoring
and objective mapping, but never retrieved into a student turn and never served by `/v1/figures`.

```powershell
# put the Term 1 book in content\sources\ (URL in content\sources\sources.yaml), then:
cd backend
python -m app.rag.cli build                       # index content + PDFs
python -m app.rag.cli stats
python -m app.rag.cli search "co-interior angles" --audience author
```
Without a build, the API indexes `content/` in memory at startup. The default `hashing` embedder is offline and
deterministic. Switch to `TUTOR_RAG_EMBEDDER=voyage` (multilingual, needed for Arabic content) for real quality.

## API (implemented)

`POST /v1/families` · `POST /v1/families/{id}/consent` · `POST /v1/students` · `POST /v1/sessions` ·
`POST /v1/tutor/next-step` · `POST /v1/homework` · `GET /v1/students/{id}/map` · `GET /v1/families/{id}/report` ·
`GET /v1/content/items` (student-safe: no answers or hints) · `GET /v1/items/{id}/diagram.svg` ·
`GET /v1/figures/{chunk_id}` (student-facing only) · `GET /v1/rag/search` (content team).
Stubbed with 501: `/v1/students/{id}/plan`, `PUT /v1/families/{id}/settings`, `/v1/subscriptions`.

## Next steps (backlog P0, §15)

1. Persistence: generate the first Alembic migration and move `store/memory.py` users onto repositories.
2. Auth: parent OTP + parent-created student credentials; enforce access rules at API **and** query layer.
3. Real model: run the 50-scenario model evaluation (§10) and grow `evals/` to match.
4. Reasoning scoring: model rubric for explanations + weekly reviewer calibration.
5. Diagnostic, mission planner, quiz-prep mode, student calendar and goals.
6. WhatsApp/email report delivery via the job queue within the study window.
7. Legal review, payment research and the safeguarding protocol before any real family uses it.
