# DocuAI: agent instructions

DocuAI turns a dropped customs document packet into an import declaration draft. Every value is linked to its source, and the few things that need a human are highlighted. It is a helper, not a gate.

**Before you change structure, add a module or add a dependency, read [ARCHITECTURE.md](ARCHITECTURE.md).**
**Before you build or change any UI, read [DESIGN.md](DESIGN.md).**

## Non-negotiable rules

1. **Facts are immutable.** Extraction writes `Observation`s. Never change one after it is written.
2. **User decisions are commands.** They are append-only. Never pre-fill them with machine values. Automatic actions use `system:*` actors.
3. **The draft is a projection.** `project()` is pure and deterministic, and does no I/O. Never edit or persist the draft as the source of truth.
4. **No special cases in code.** Never branch on a supplier, product, brand, layout or language. Put that knowledge into prompt hints (data), the rule catalogue (data), company memory, or a corpus packet.
5. **LLMs perceive, code decides.** No arithmetic, comparison or precedence inside prompts.
6. **One path.** No feature flags that fork the pipeline. A new extractor is a new `extractor_version`: compare it on the corpus, switch over, and delete the old one.
7. **Small files.** At most 500 lines per file. Respect the module budgets in ARCHITECTURE.md §13.
8. **Types at boundaries.** Use Pydantic models across modules. Never pass `dict[str, object]`, `Any` or `object` across modules, and don't use `getattr` duck typing. Use `Decimal` for money, mass and quantity, never `float`.
9. **Async I/O.** CPU-heavy work goes through `asyncio.to_thread`. Never start threads with their own event loops.
10. **No regex on document text.** Finding values in documents is the LLM's job, with citations. Regex is allowed only in `core/validators` (to check the format of already extracted values) and in number parsing. CI rejects `import re` anywhere else.
11. **Thin routes.** `api/` validates input, calls one service and returns a response model. No business logic there.

## Dependency direction (enforced by import-linter)

```
api → {jobs, accounts}
jobs → {projection, ingest, extract, hs, reference, export}
projection → {checks, draft}
{ingest, extract, hs, reference, export} → draft → facts → core
checks → draft (model and field keys only) · llm ← {ingest, extract, hs}; jobs only wires llm
{facts, jobs, accounts} → db → core · nothing imports api
```

## Workflow

- **Bug.** First reproduce it as a failing unit test, or as a corpus packet if it depends on a real document. Then fix it. Keep the test.
- **A new document quirk** (a layout or wording we don't handle yet). Add a corpus packet, then fix it by improving the prompt, schema, slot normalisation or rule data. Never fix it with a code branch.
- **Corpus score.** Every change that touches extraction, the projection or checks reports the corpus score before and after (`uv run poe corpus`). The run fails on a regression against `corpus/baseline.json`.
- **Snapshots.** Never update an expected value only to make a test pass. A score diff has to justify the change.
- **Small changes.** One concern per change, about 400 changed lines at most (generated code excluded).
- **The old repo** (`../customs_automation`) is read-only reference material. Never import from it. Port code only through the reviewed list in [docs/porting.md](docs/porting.md), and fix the issues listed there while porting.
- **Frontend.**
  - API types are generated from OpenAPI, never written by hand.
  - Build screens only from `frontend/src/ui/` components. A new visual pattern needs a new component, a `/design` entry and a DESIGN.md section, all in the same change.
  - Use semantic tokens only. No hex values and no inline styles.
  - Format every number, amount, date and code through `format.ts`.
  - Every user-visible string goes through i18n (bg + en).

## Commands

Run everything from the repository root. The task runner is poethepoet (works on Windows; no `make`). Keep this section accurate.

```
uv sync                  # install backend + tooling (Python 3.12)
docker compose up -d db  # Postgres for the DB tests (the gates need it)
uv run poe gates         # every quality gate; must be green before a commit
uv run poe lint          # ruff check
uv run poe format        # ruff format (format-check is the gate)
uv run poe typecheck     # mypy --strict backend/src tools
uv run poe imports       # import-linter (contracts in pyproject.toml)
uv run poe file-size     # no source file over 500 lines
uv run poe no-regex      # `re` only in core/validators and core/numbers.py
uv run poe corpus-check  # every corpus/packets/*/expected.json is schema-valid
uv run poe test          # pytest without the Postgres tests
uv run poe test-db       # pytest -m postgres (needs `docker compose up -d db`)
uv run poe api           # dev API server on :8000
uv run poe api-types     # regenerate frontend/src/api/generated from OpenAPI (api-types-check is the gate)
uv run python -m docuai.accounts.cli create-company --name "…" --admin <username>   # first company + admin
uv run poe web-install   # npm ci in frontend/ (Node 22+)
uv run poe web           # Vite dev server on :5173 (proxies /api to :8000)
uv run poe web-typecheck # tsc --noEmit
uv run poe web-lint      # eslint (no `style` prop) + stylelint (no raw colours outside tokens.css)
uv run poe web-test      # vitest
uv run poe web-e2e       # Playwright: /design screenshots in bg and en (DESIGN.md §2)
uv run poe web-smoke     # Playwright end-to-end smoke: sign in, drop a synthetic packet, draft, BG415A (needs the db; own database docuai_e2e, replayed recordings, ports 8100/5175)
```

uv run poe corpus        # replay the development packets through the pipeline and score them
uv run poe corpus-record # live provider calls, refresh recordings (needs keys in .env)
uv run poe synth        # render corpus/synthetic/specs/*.yaml into synthetic packets
uv run poe corpus-synthetic  # score the synthetic packets on their own (add --live to record)
uv run poe cmr-eval --gold <gold_labels.json> [--llama <csv>] [--limit N] [--live] [--ocr provider:model] --data <dir>   # CMR accuracy vs a hand-labelled set
uv run poe seed-cache    # load the corpus recordings into the app cache (dropping corpus files then costs nothing)
uv run poe hs-import     # import HS knowledge (notes, CN notes, BTI) from ../customs_automation into hs_passages
uv run poe hs-embed      # fill the knowledge vectors with the local model (about 3 h for all; resumable)

## Definition of done

- Tests pass, including the corpus in replay mode.
- mypy strict, ruff and import-linter are clean.
- No file over 500 lines.
- No new special case and no new flag.
- User-visible strings exist in both bg and en.
