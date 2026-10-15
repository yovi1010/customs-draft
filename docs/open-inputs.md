# Open inputs: what the project needs from a person

Things code can't settle. Each item says what is blocked until it's done. Keep this list current: add an item when work stops on a human decision, and delete it once it's resolved.

## Blocking

| # | What | Why / what it unblocks | How |
|---|---|---|---|
| 1 | **Docker Desktop** running on the dev machine | `docker compose up`, the v1 migration, auth integration tests, end-to-end login (M0 exit), and from M1 the queue, API and workspace (M1-7 onwards) | Install Docker Desktop. Check that `docker version` works in a terminal, then restart the Claude app so the session picks up the new PATH. |
| 2 | **Mistral API key** | M1-2 OCR on real pages (9 of 10 invoices are scans), recordings for replay | Add `MISTRAL_API_KEY=…` to `.env` at the repo root (gitignored). |
| 3 | **Key for the extraction model** | M1-3/M1-4 live extraction, recordings, the corpus score | Add one of `MISTRAL_API_KEY` (already covers it), `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` to `.env`. The default adapter is Mistral (EU); others are added if the bake-off needs them. |
| 4 | **Consent to send the real (non-anonymised) packets to the providers**, and whether processing must stay in the EU | Any live OCR/LLM call on corpus packets | A yes/no from the company, plus EU-only yes/no. |

## To do right after Docker works (no decision needed)

| What | Why |
|---|---|
| `docker compose up -d db`, then `uv run poe test-db` (8 tests: schema, immutability trigger, auth, packet store). Fix what fails, then add `test-db` to the `gates` sequence in `pyproject.toml`. | The v1 migration was rendered offline and the DB code has never run against Postgres. |
| `docker compose up --build`, create an admin with the CLI, log in at http://localhost:8080 | M0 exit criterion (end-to-end login). |
| Look at /design and a processed packet's workspace in the browser (every screen is behind sign-in, which needs Postgres) | The workspace (packet bar, tiles, goods table, attention queue, inspector with the source-page viewer) is covered by tests with a stubbed API and a mocked PDF.js, but has not been seen rendered. Check a rotated page and a scan (OCR block geometry) in particular. |
| Replace the workspace's re-fetch while a packet is processing with SSE on Postgres LISTEN/NOTIFY (`api/packets.ts` `PROCESSING_REFETCH_MS`) | Tracked deviation from ARCHITECTURE.md §8 ("the browser never polls"); SSE needs a database to build and test. |

## To do right after the keys arrive (no decision needed, just a live run)

| What | Why |
|---|---|
| `uv run poe corpus-record --packet tr-soap-noodles-sea-2020` first (one packet), check `corpus/report.json`, then `uv run poe corpus-record` for all development packets and `uv run poe corpus --save-baseline` | Gives M1 its first real score and the baseline that later changes are compared against. |
| Run one live Mistral OCR call on a development packet and check the response shape against `ingest/mistral_ocr.py` (blocks + bboxes + HTML tables; markdown fallback) | The parser follows the shape the old app consumed; the current API may differ. ARCHITECTURE.md §8.1 also asks to confirm the geometry granularity. |

## Decisions (not blocking yet)

| # | What | Needed by |
|---|---|---|
| 5 | **Bake-off scope:** Azure Document Intelligence or Google Document AI accounts available? Otherwise M1 compares Mistral OCR with a vision model reading page images. | M1-11 bake-off |
| 6 | **PyMuPDF licence (AGPL).** A hosted commercial product likely needs Artifex's commercial licence, or another PDF library. | before the pilot |
| 7 | **WCO explanatory notes licence** (ARCHITECTURE.md §17.2) | before any paying customer |

## Verification by a broker

| # | What | Where |
|---|---|---|
| 8 | **Verify the 10 corpus `expected.json` files** and set `"status": "verified"`. Recurring doubts: package kind (filed PC vs documents' JB/PX), origin (filed EU vs BE/DE), the SET_4 second CMR, SET_3 `DOC-01` (are transit declarations transport documents?), SET_7 being an H2 warehousing declaration. | each packet's `notes.md` lists its doubts |
| 9 | **Bulgarian UI glossary** (DESIGN.md §8) and the bg catalogue wording | `frontend/src/i18n/bg.json` |
| 10 | **EUCDM DE numbers** marked "verify" in the field registry: delivery-terms sub-elements, item price, exporter | `backend/src/docuai/draft/field_keys.py` |
| 11 | **SET_1 `files/11-atr.pdf`** (7 MB) was classified without being read: confirm it is the 10 German A.TRs | `corpus/packets/de-hdpe-granules-road-2024/notes.md` |

## Housekeeping

| # | What |
|---|---|
| 14 | **Intermittent gate failure:** twice `uv run poe gates` failed once with output discarded and then passed unchanged (3 of 3 reruns green). If it recurs, keep the output and find the step. |
| 12 | **Anonymise the packets** before `files/`, `reference/` or `recordings/` leave this machine (they are git-ignored until then). |
| 13 | **Branches:** `m0-foundations` and `m1-ingest` (stacked on it) are not merged into `main`; there is no remote yet. Merge when M0 is verified with Docker. |
