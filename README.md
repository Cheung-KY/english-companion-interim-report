# English Learning Companion: stage-2 prototype (no online LLM)

Primary-school English practice built on a **retrieval core**: curated lessons are chunked, embedded and indexed
(sentence-transformers + FAISS); learners work through **static Key Stage 1 learning tasks** from a content database, explore vocabulary cards and ask
questions that are answered with **highlighted evidence from approved lessons**. No online LLM is called anywhere.

## Run it
```bash
cd backend
python -m venv .venv 
.\.venv\Scripts\Activate.ps1       # Python 3.12
pip install -r requirements-dev.txt
uvicorn app.api.main:create_app --factory --reload       # then open http://127.0.0.1:8000
```
First start imports `data/corpus`, builds the index and creates `data/app.sqlite`. If sentence-transformers or its
model is unavailable (e.g. offline) the app uses a deterministic **hashing fallback embedder** and says so in
Library → Search index. Rebuild the index after installing the real model.

Without a web server: `python scripts/demo.py "past tense of go"`.
Add tasks: Library → Learning tasks → Import tasks (see `docs/content_schema.md`).

## Test
```bash
cd backend 
python -m unittest discover -s tests -t . -v      # or: pytest
```
Core tests need only NumPy. API tests run when FastAPI and httpx are installed.
Frontend helper tests (Node 22+, no dependencies): `node --test web/tests/ui.test.mjs`
Page smoke test (needs the server running, e.g. `uvicorn ... --factory`): `node web/tests/smoke/smoke.mjs` plays all four tasks to the end through the real Practice page code (set `API_BASE` if the server is not on port 8000).

## What is in this stage
| Area | Where | Notes |
|---|---|---|
| Chunking | `app/ingestion/` | sentence / paragraph / fixed; offsets index the normalised text |
| Embeddings, index, search, evidence | `app/retrieval/` | cosine via exact inner product; FAISS or NumPy; term highlighting |
| Safety | `app/safety/` | query screen (distress, PII, adult, violence, insults), abstention below a score threshold, only `approved` lessons are indexed |
| Vocabulary | `app/vocabulary/`, `data/vocab/` | 40 seed word cards (meaning, examples, emoji picture, related words, "seen in stories") |
| Learning tasks (replaces the old rule-based question bank) | `app/content/`, `data/content/` | 4 KS1 tasks (grammar, vocabulary exploration, reading, role-play), each following the five task features, for one learner working alone; every question has one best answer; no typing (click, or drag/tap words out of word boxes); pictures instead of text descriptions (real photos once added, emoji until then); grade-specific vocabulary sets (P1 6 words one at a time, P2 8 words 2–3 at a time, P3 8 words in small groups); dialogue/story/menu stay visible beside the questions; grade-based feedback (P1 very short, P2 short + example, P3 clear + example) that always starts with Correct! or Not correct. and shows the answer in bold; validated import, teacher approval, server-side checking with partial marks. Format: `docs/content_schema.md` |
| Metrics | `app/evaluation/metrics.py` | Recall@k, MRR, nDCG with span-based gold evidence (runner and QA set come in stage 4) |
| API | `app/api/` | thin FastAPI layer over `services/companion.py` |
| Frontend | `web/` | plain HTML/CSS/JS: Practice, Words, Ask, Evidence, Library |

## Known limitations (deliberate for this stage)
- **Pictures:** the vocabulary tasks need 22 real photos (`web/assets/img/vocab/README.md`). Until they are added the page shows emoji. Run `python scripts/check_pictures.py` (from `backend/`) to see what is missing.
- Corpus and word list are small **original seed data**, not EDB material; replace with approved curriculum resources.
- Task content is a small, hand-written seed set marked `draft_for_teacher_review`; pictures are text descriptions until illustrations are added. Set `seed_approved = false` in `configs/app.toml` for classroom use so a teacher approves each task first.
- Pictures are emoji; add licensed images to `web/assets/` and fill each word's `image` field.
- No accounts, progress tracking or teacher dashboard yet (stage 3). Attempts are stored without any user identifier.
- Safety blocklists are starter lists; extend and measure them with a probe set. Abstention thresholds in
  `configs/app.toml` need calibration on a dev QA set.
- The LLM layer is intentionally absent: `Settings.llm_enabled` is always false.
