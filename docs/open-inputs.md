# Open inputs: what the project needs from a person

Things code can't settle. Each item says what is blocked until it's done. Keep this list current: add an item when work stops on a human decision, and delete it once it's resolved.

## Done (2026-10-16)

Docker Desktop installed; `MISTRAL_API_KEY` and `OPENAI_API_KEY` in `.env`; consent given to send the development packets to Mistral. With that: the Postgres tests run in the gates, `docker compose up --build` works, login works end to end, the workspace and the source-page viewer were checked on a real processed packet, the Mistral OCR response shape matched the parser, and the 7 development packets are recorded with a baseline (`corpus/baseline.json`, field accuracy 0.607 against draft expectations).

## Decisions

| # | What | Needed by |
|---|---|---|
| 1 | **EU-only processing?** Consent covered Mistral. Using `OPENAI_API_KEY` in the bake-off would send documents to OpenAI: confirm that is acceptable, or keep the bake-off to Mistral. | M1 bake-off |
| 2 | **Bake-off scope:** Azure Document Intelligence or Google Document AI accounts available? Otherwise M1 compares Mistral OCR with a vision model reading page images. | M1 bake-off |
| 3 | **PyMuPDF licence (AGPL).** A hosted commercial product likely needs Artifex's commercial licence, or another PDF library. | before the pilot |
| 4 | **WCO explanatory notes licence** (ARCHITECTURE.md §17.2) | before any paying customer |
| 5 | **Your own admin account.** A local test account `dev-admin` exists (password in `data/dev-admin-password.txt`, git-ignored). Create yours with `docker compose exec api python -m docuai.accounts.cli create-company --name "…" --admin <username>`. | when you start using the app |

## Verification by a broker

| # | What | Where |
|---|---|---|
| 6 | **Verify the 10 corpus `expected.json` files** and set `"status": "verified"`. Until then the corpus score measures against drafts. Recurring doubts: package kind (filed PC vs documents' JB/PX), origin (filed EU vs BE/DE), the SET_4 second CMR, SET_3 `DOC-01` (are transit declarations transport documents?), SET_7 being an H2 warehousing declaration, and whether a credit note's amount belongs in the invoice total (SET_6). | each packet's `notes.md` lists its doubts |
| 7 | **Bulgarian UI glossary** (DESIGN.md §8) and the bg catalogue wording | `frontend/src/i18n/bg.json` |
| 8 | **EUCDM DE numbers** marked "verify" in the field registry: delivery-terms sub-elements, item price, exporter | `backend/src/docuai/draft/field_keys.py` |
| 9 | **SET_1 `files/11-atr.pdf`** (7 MB) was classified without being read: confirm it is the 10 German A.TRs | `corpus/packets/de-hdpe-granules-road-2024/notes.md` |

## Housekeeping

| # | What |
|---|---|
| 10 | **Intermittent gate failure:** twice `uv run poe gates` failed once with output discarded and then passed unchanged. If it recurs, keep the output and find the step. |
| 11 | **Anonymise the packets** before `files/`, `reference/` or `recordings/` leave this machine (they are git-ignored until then). |
| 12 | **Branches:** `m0-foundations` and `m1-ingest` (stacked on it) are not merged into `main`; there is no remote yet. M0's exit criteria are now met, so they can be merged when you're ready. |
