# Porting inventory from customs_automation

The old repo, `../customs_automation`, is **reference material only**:
- Never import from it.
- Port only what is listed here.
- Read each file before porting it, and fix the listed issues during the port.

Paths are relative to `customs_automation/src/customs_assistant/` unless they start with `app/`, `docs/` or `tests/`.

## Port (reviewed copy)

| What | From | Lines / old deps | To | Action and known issues |
|---|---|---|---|---|
| `Observation`, `ObservationSource`, `ExtractionSourceRowIdentity`, ID builders | `core/observations.py` | 385 / none | `facts/observations.py` | Port. Production in the old app never used it, but it is the right fact model. **Ported (M0):** dropped `superseded_by` (setting it later would mutate a fact; superseding is a command), `ReviewedObservationFact` and `ObservationCandidate` (review layer, left behind). Added `row_id` (§6.2) and `line_ids` (layout-line citations). `artifact_*` renamed to `file_*` (§6.1). |
| `ExactCustomsNumber` | `core/observations.py:126-252` | | `core/numbers.py` | Lives with number parsing, the one place besides `core/validators` allowed to use `re`. **Ported (M0) with fixes:** dropped `from_legacy_float`. The decimal separator is an explicit input instead of a hard-coded locale list. Unclear tokens are marked `ambiguous` instead of guessed: the old parser read `"1.226"` with no locale as 1.226 (could be 1226 kg), `"12.5"` under `de-de` as 125, and `"1,5"` under `en` as 15. |
| Unit families (PACKAGES / COUNT / MASS / VOLUME …) | `core/measurement_units.py` | 253 / none | `core/units.py` | Port. The old `batch/declaration_lines.py:158-188` put PCS together with PALLETS. Do not reproduce that. **Ported (M0):** exact lookup on the extracted unit token. The regex fallbacks that dug units out of free text and `parse_amount` (a second number parser) were dropped. Codes are UN/ECE Rec. 20 units and Rec. 21 package kinds. |
| Money helpers | `core/money.py` | 568 / none | `core/money.py` | Review first; keep only what the slots need. The unit-like-currency list is duplicated in 3 places in the old repo. Keep one. |
| Typed validators (EORI, HS shape, etc.) | `batch/document_intelligence/typed_validators.py` | 223 / 6 | `checks/` helpers | Port the functions and drop the old dependencies. |
| Citation-based extraction schema (region/observation ids) | `batch/document_intelligence/extraction_candidates.py:58-196` | 504 / 1 | `extract/schemas/` | Use it as a template. In the old app it only ran when the model name contained `gpt-6-luna` (`structured_extraction.py:7413`). Here it is the only path. |
| Mistral OCR call + bbox normalisation | `batch/ocr.py` (`_mistral_ocr_document_payload` ~748, `_extract_with_mistral_ocr_result` ~1799, `_bbox_from_provider` ~1102) | 2935 total | `ingest/ocr.py` | Port only the provider call and the bbox normalisation. Leave the rest (quality heuristics, queue). |
| LLM provider adapters | `core/llm_providers.py` | 1770 / 11 | `llm/` | Rewrite the interface thin, keeping the OpenAI, Anthropic, Google and Mistral adapters. **Fix:** never silently drop parameters; the old code dropped `temperature` for any `gpt-5`/`o1` model (`:707`). Add structured outputs and record/replay. **Done differently (M1):** the old file has no Mistral LLM adapter (Mistral was OCR only), Anthropic ignored `json_mode`, and only one OpenAI model used structured outputs. The interface was written fresh in `llm/` (structured outputs only, unsupported parameters raise, record/replay); the adapters are Mistral chat and OpenAI Responses (no `temperature`: the GPT-5 family rejects it, and it is refused rather than dropped). Anthropic and Google adapters are added only if a comparison needs them. |
| BG415A XML writer | `misv/bg415a/xml_writer.py` | / lxml only | `export/bg415a/xml_writer.py` | Fixes listed below. |
| XSD validator + XSD bundle | `misv/bg415a/xsd_validator.py`, `misv/schemas/misv_5_07/xsd/*.xsd` (8 files) | / `misv.release_manifest` | `export/bg415a/` | Pass `schema_dir` explicitly and delete `_verify_bundled_release` (`:258`). |
| EUCDM DE numbers per field | `misv/bg415a/field_catalog.py` | | `draft/field_keys.py` metadata | Use the 12-digit EUCDM numbers. **Fix:** `DeclarationType` is tagged `11 02` but should be `11 01`. `taricCode` is tagged `18 09 059`, likely `058`; verify. Do **not** use the `x/y` map in `batch/declaration_export.py:535-724`; 4 of its labels are wrong (1/8, 4/16, 4/17, 4/18). |
| Default declaration template | `misv/bg415a/export_state.py:107-117` | | `reference/` config | H1 / IM / A / 40 / 00 / 000. |
| TARIC validation, declarability check, BTI/ECJ retrieval | `classification/classifier.py` (~700 retrieval, ~792-823 sibling + declarability) | | `hs/` | Identify the exact clients during M3. Do **not** port the product-specific guardrails in `batch/declaration_classification.py:2383-2742` (INOVYN PVC, phosphoric acid, perlite) or `taric_enrichment.py:1074,1165`. They become corpus packets. |
| HS knowledge data | repo root `data/bti.duckdb` (1.02M rulings, 122k valid) + `setup_bti_database.py`; `data/hs_notes/customs_hierarchy.json` (HS legal notes + WCO explanatory notes, parsed from a PDF; the WCO notes are included for the demo and evaluation until a licence decision; decided 2026-10-18), `data/hs_notes/parsers.py`; CN notes loader in `classification/context.py` (~300) | | `hs/` knowledge index (pgvector + Postgres full text) | **Ported (M3, 2026-10-18)** by `tools/hs_import.py` (`uv run poe hs-import`) into `hs_passages`: 102 legal notes, 1,794 WCO notes, 2,363 CN notes and 313,967 BTI rulings (valid, plus those that ended in the last 5 years; without the holder's name and address). The overlapping records of `customs_hierarchy.json` are merged, the fullest text winning. The `�` characters were a terminal display artefact, not damage in the file. Full-text search first; embeddings (pgvector) only if keyword search proves too weak. |
| Accepted BG415A declarations (your own submitted XMLs) | outside the repo | | `reference/codelists/` seeds | Extract the codes actually accepted by MISV for the Bulgarian NL lists (ARCHITECTURE.md §17.1). |
| UI strings | `app/locales/bg.json`, `app/locales/en.json` | | `frontend/src/i18n/` | Copy selectively, only strings for screens that exist. |
| Visual reference | `DESIGN.md`, `docs/prototypes/draft-decision-redesign.html`, `app/pages/batch_flow/ui.py:18-1062` (CSS) | | `frontend/src/styles/tokens.css` | Turn the hex values into tokens. Keep: the tile strip, two-line value chips, TARIC grouped 4-2-2-2, the amber left bar for missing/edited fields, skeleton cells + "Recalculating…" banner, the sticky footer. |

### BG415A XML writer: fixes required during the port
- **DECLARANT is silently dropped** when there is no TIN/EORI (`xml_writer.py:113-115`), which makes the XML schema-invalid. Raise a `PTY-01` finding instead.
- It never writes INVOICELINE, REPRESENTATIVE, BORTRANSMEANS, ARRIVALTRANSPORTMEANS, Preference, CUSTOMSVALUATION or addresses. Add them.
- `transport.mode` is written as InlandModeOfTransport (`:150`). Separate the mode at the border from the inland mode.
- ORIGIN is written as either non-preferential or preferential, never both (`:222-226`). Write both when both are known.
- Supplementary units: the old `wip_export.py:277` copied the commercial quantity whenever the unit wasn't kg. Take supplementary units only from the `supplementary_units` slot (ARCHITECTURE.md §6.3).

## Harvest as data (not code)

| Source | Becomes |
|---|---|
| `tests/reproductions/` (237 scripts, Apr–Jun 2026) | Corpus packets and unit tests for the cases that still apply. Each one is a real edge case. |
| `tests/test_*_regressions.py`, `tests/test_ticket_*.py` | Same as above |
| `docs/audits/`, `docs/plans/`, `docs/quality/` | Rule-catalogue ideas, tolerances, findings wording |
| `misv/bg415a/readiness.py`, `business_rules.py` | BG business rules (RBG022 Σ gross, LRN regex, mandatory fields) as catalogue entries |
| `batch/document_intelligence/signal_dictionaries.py` (15 languages) | Multilingual label hints for prompts (data), if extraction needs them |
| Turkish e-Fatura, ATR, B/L-covers-more-cargo cases | Corpus packets |

## Leave behind

These are not ported, even partially:
- `batch/document_intelligence/structured_extraction.py`, plus the repair, fusion and coverage passes;
- the reconciler and regex triage;
- the review-state and correction layers (`review_state.py`, `review_corrections.py`, `_preserve_manual_draft_overrides`);
- `processor.py`, `orchestration.py`, `decision_pipeline.py`;
- `app/main.py`, `app/pages/batch/fasthtml_routes.py`, `app/pages/batch_flow/*` (as code);
- the duplicate domain files in `batch/` (origin, valuation, classification, duty).
