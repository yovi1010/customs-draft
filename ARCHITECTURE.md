# DocuAI: architecture

Status: draft for review · 2026-10-15

This is the foundation document. Read it before you change structure, add a module or add a dependency.
The engineering rules in §3 are not optional. They exist because the previous codebase (`customs_automation`) broke down without them. §15 explains why.

---

## 1. Product in one paragraph

DocuAI helps customs brokers and trade compliance officers. You drop a document packet (invoice, packing list, CMR or B/L, proof of origin). In under a minute you get an **import declaration draft** you can download. Every value is linked to the place in the document it came from, and the few things that need a human are highlighted. It is a **helper, not a gate**: it almost never stops you from finishing.

## 2. Product principles

1. **Draft first.** Every packet produces a draft. Fill every field you can, and never leave a field blank just because you are unsure.
2. **Attention, not permission.** Never ask the user to confirm intermediate steps. Show where the system is unsure and why, and let the user fix it in any order or not at all.
3. **Every value has a source.** A value comes from a document region, a rule, a reference lookup or a user command, and the UI can always show which.
4. **Blockers are rare.** There are only three hard stops:
   - no invoice-like document in the packet;
   - no readable goods lines;
   - no readable files.

   Everything else is a finding.
5. **Fast.** Something visible within 2 s of the drop. A usable draft for a typical 4–6 document packet in under 60 s. Edits feel instant (under 100 ms).

## 3. Engineering rules

### The five rules

1. **Facts are immutable.** Extraction writes `Observation`s: a value plus its source (document, page, polygon), confidence, and the extractor version. Nothing downstream changes them. Re-extraction writes new observations next to the old ones.
2. **User decisions are commands.** Every user action is an append-only `Command`: choose a candidate, set a value, change a document type, accept an HS suggestion. To undo, append a new command. Commands are never pre-filled with machine values.
3. **The draft is a projection.** `draft = project(facts, reference data, precedence, commands)`. It is a pure, deterministic function, fast enough to run on every keystroke. The draft is never edited directly, and it is never the source of truth.
4. **No special cases in code.** Logic specific to one supplier, product, layout or language does not go in the code. It goes into one of:
   - prompt hints (data);
   - the rule catalogue (data);
   - company memory;
   - a corpus test packet.

   Review rejects code like `if "inovyn" in description`.
5. **LLMs perceive, code decides.** LLMs classify documents, extract values with citations and suggest HS codes. Deterministic code does all normalisation, arithmetic, comparison, precedence and unit conversion.

### Guardrails

- **One path.** There are no feature flags that fork the pipeline. An experimental extractor is a new `extractor_version`, compared on the corpus and then switched over. Old versions are deleted, not kept behind a flag.
- **Small files.** No source file over 500 lines, enforced in CI. Each module has a line budget (§13). If we reach it, we stop and look at why.
- **Types at boundaries.** Pydantic models cross module boundaries. Values typed `dict[str, object]`, `Any` or `object`, and `getattr` duck typing, are not allowed across modules. Money, mass and quantities use `Decimal`, never `float`.
- **No regex on document text.** Finding values in documents is the LLM's job, with citations. Regex is allowed only:
  - in `core/validators`, to check the format of values that have already been extracted (EORI, LRN, HS digits, ISO codes, MRN, container check digits);
  - inside number parsing.

  A CI check rejects `import re` anywhere else.
- **Async I/O.** All I/O is async. CPU-heavy work (PDF rendering) goes through `asyncio.to_thread`. Threads never run their own event loops.

## 4. Scope

**v1 (the "switch-over" release, end of M3):**
- **Declaration:** import, standard procedure, H1 dataset, Bulgarian BG415A XML (MISV 5.07). Default template is `H1 / IM / A / 40 / 00 / 000`.
- **Documents:** every document is classified. Extraction effort is tiered by what the document changes in the declaration (§4.1).
- **Inputs:** PDF (native or scanned), JPG and PNG. Merged multi-document PDFs are split.
- **Outputs:** the draft on screen; BG415A XML (always; when values are missing it says so, and MISV rejects it until they are filled); an Excel export of lines; a PDF summary with a cover sheet listing unresolved findings.
- **Helpers:** HS code suggestions, a TARIC duty estimate (informational only, because MISV computes the real duty), and customs value with freight and insurance additions.
- **Languages:** UI in Bulgarian and English from day one.

**Not in v1:**
- export and transit declarations;
- chat;
- the mobile app;
- email intake;
- multi-user review and assignment;
- company memory beyond HS codes.

### 4.1 Document types

A document is worth extracting only if it changes at least one of:
- a declaration value;
- the duty outcome;
- a document code required on the declaration (DE 12 03).

Everything else is classified and stored, but not extracted.

Document types and their extraction schemas live in a **registry (data)**. Tier 2 shares one extractor, `extract_key_fields` (number, date, issuer, invoices covered, amount, origin, gross mass, packages). Adding a type means adding a schema, a prompt and a corpus packet; no pipeline code changes. The classifier can use a broad label set (the old app had 58 types), because extraction effort follows the tier, not the label.

| Tier | Types | Extracted | Why it matters |
|---|---|---|---|
| 1 · full | commercial and proforma invoice, packing list, CMR, B/L, sea waybill, AWB, rail waybill | all header and line fields | the draft itself |
| 2 · key fields | EUR.1, EUR-MED, origin statement on the invoice, certificate of origin | number, date, issuer, origin, invoices covered | preferential duty; non-preferential origin for anti-dumping and similar measures |
| | A.TR | number, date, invoices covered | proves free-circulation status (EU–Turkey customs union), not origin; gives the duty exemption |
| | freight or service invoice (`extract_services`) | each service line: description, kind (fixed list), amount, places and their countries; VAT rate | customs value additions up to entry (EXW, FCA, FOB …); costs after entry into the VAT base (`draft/services.yaml`, docs/decisions/service-invoices.md) |
| | insurance certificate or policy | amount, currency | none yet: the amount is the insured value, not the premium |
| | transit declaration (T1/TAD), temporary storage, notice of arrival | MRN or reference, office, packages, gross mass | previous document on the declaration; cross-checks |
| | phytosanitary, veterinary/health, CHED, CITES, import licence, inspection and conformity certificates | type, number, date, issuer, goods and quantity covered | documents required by TARIC measure conditions |
| 3 · classify and store | certificate of analysis or quality, technical or safety data sheet, mill test, weight certificate, contracts, orders, payment documents | nothing by default | CoA and technical sheets go to the HS agent as context (composition, purity); otherwise archive |

**TARIC measure conditions decide which certificates matter.**
1. For each commodity code and origin, the `reference` stage loads the measures and their conditions, e.g. "N851 phytosanitary certificate required".
2. The projection looks for a matching document in the packet.
3. If it finds one, the document's code, number and date go onto the item.
4. If it doesn't, the projection raises `DOC-02`, e.g. "TARIC requires a phytosanitary certificate (N851) for this code".

The EU TARIC web service returns measures without their conditions, so the conditions are read from the UK Trade Tariff's XI service, like the supplementary units (§17.2; `reference/conditions.py`). Which conditions are requirements (TARIC refuses the goods without one of the options) and which packet document type is which document code is rule data (`draft/document_codes.yaml`). Options are alternatives: a condition is met by any one of them, and when one is the declarant's statement (a Y-code such as "goods not concerned") or a condition no document shows, `DOC-02` is information ("one of these"), never a missing document. `DOC-02` never blocks.

That way certificates are checked against what the law requires for this code, instead of being extracted "just in case".

## 5. User experience

There are two screens. Export is a dialog.

### 5.1 Inbox
- Shows a list of packets with their status: *Processing · Needs attention (n) · Draft ready · Exported*.
- **Dropping files anywhere in the app creates a new packet and opens its workspace immediately.** There is no confirmation screen in between.

### 5.2 Workspace

```
┌ Packet TR-0412 · Import H1   [Invoice ▾][Packing list ▾][CMR ▾][+]   2 decisions · 1 check   [Export] ┐
├──────────────┬────────────────────────────────────────────────┬──────────────────────────┤
│ ATTENTION    │ Shipment │ Parties │ Values │ Packages & mass │ Office │ INSPECTOR                │
│ queue        │ ──────────────────────────────────────────────── │  field detail + candidates│
│ (by impact)  │ Line │ Description │ Pkgs │ Net │ Gross │ TARIC │ │  ───────────────────────  │
│              │      │             │      │     │       │ Origin│ │  source page, bbox        │
│              │      │             │      │     │       │ Value │ │  highlighted (PDF.js)     │
├──────────────┴────────────────────────────────────────────────┴──────────────────────────┤
│ Unsigned local draft · not a filing                         Saved ✓                          │
└───────────────────────────────────────────────────────────────────────────────────────────┘
```

**Top bar**
- **Document chips.** Each one shows the detected type with a dropdown to fix it inline. Fixing a type appends a `SetDocumentType` command and re-extracts only that document. **There is no step where the user approves each classified file.**
- **Status counts:** decisions, checks and blockers.
- **Export.** Always enabled.

**Left: attention queue**
- Shows findings sorted by impact (value or duty affected, then severity).
- Each card says what the problem is, which value the draft used, and the rule behind that choice. It has 1–3 action buttons, and each button is a command template.
- Keyboard: `J`/`K` to move between findings, `1`/`2`/`3` to pick a candidate, `Enter` to accept, `E` to edit.

**Centre: the draft.** This carries over the current Draft screen, which the user likes:
- **Summary tiles:** Shipment · Parties · Values · **Packages and mass** (new; the old screen had no weights) · Customs office. A tile opens its header fields in the inspector.
- **Goods table:** Line | Description | Packages | Net (kg) | Gross (kg) | TARIC | Origin | Value | Duty (est.).
- **Two-line value chips.** The value goes on top, and a provenance line goes underneath: "from invoice", "suggestion", "typed", "Art. 70".
- TARIC codes are grouped 4-2-2-2.
- **Field status.** Every field has a status dot:
  - auto (confident);
  - check;
  - decision (sources disagree);
  - edited (a user command);
  - missing.

  Missing and edited fields keep the amber left bar.
- Inline editing saves on blur. Every input auto-saves, so there are no "Save" buttons.

**Right: inspector.** This replaces the old modal "sheets", so there are no modals in the core flow.
- Selecting a chip, tile or finding opens:
  - the field's detail: chosen value, candidates from each document, the rule used, and actions;
  - the **full source page with the evidence polygon highlighted**.
- If documents disagree, there is one tab per candidate source.
- The TARIC detail shows the code hierarchy, "why this code", alternatives and measures.
- The value detail shows a ledger from item price, through additions and deductions, to the customs value.

**Live fill**
- The workspace streams in over SSE: document chips → header → lines → HS suggestions → findings.
- Cells being refreshed show skeletons, and the "Recalculating…" banner is kept.
- The user can work while processing continues.

### 5.3 Export dialog
- PDF summary and Excel are always available.
- BG415A XML is always available, complete or not: the export is never a gate. An incomplete XML leaves each missing element out and lists the gaps in a comment at its top; the dialog says how many values are missing and that MISV will reject the file until they are filled, and lists them, each linked to the field in the workspace. The XSD check still runs; its errors are reported as information, not as a reason to withhold the file.
- The cover sheet lists every unresolved finding.

### 5.4 Design language
**[DESIGN.md](DESIGN.md) covers this in full.** It defines tokens, status semantics, components, formatting, voice, interaction and accessibility, and how all of it is enforced (tokens only, a shared component library, the `/design` page with visual regression tests).

### 5.5 Inconsistencies: draft first, then resolve
- **An inconsistency never stops the draft.** Only the three blockers in §2 do. Instead, the projection:
  - picks a value by precedence (§9.2);
  - marks the field `decision`;
  - shows every source's value in the inspector;
  - raises a finding ranked by impact.
- **For each finding, the user can:**
  1. **Resolve it.** Choose a candidate or type a value. This is one command; the projection reruns in milliseconds and updates totals, customs value, the duty estimate and the checks. No LLM call is made.
  2. **Accept it as is.** Keep the draft's value, optionally with a note. The finding is marked accepted and stays on the export cover sheet.
  3. **Leave it open.** Export still works. The export dialog notes "n decisions still open", and the cover sheet lists them.

  Some mismatches can't be resolved on screen (e.g. the CMR says 12 pallets and the packing list says 10). Options 2 and 3 exist for those.
- **Recalculation is scoped to what changed** (target times):

  | User action | What reruns | Target |
  |---|---|---|
  | choose or edit a value, accept a finding | projection only | < 100 ms |
  | change origin or commodity code | projection + TARIC lookup for the affected lines | 1–3 s |
  | change a document's type | re-extract that document only; the others come from cache | 10–30 s |
  | add or replace a document | ingest + extract the new document | 10–30 s |

- **Corrected documents.** When a supplier sends a corrected invoice, the user drops it into the same packet and marks it as replacing the old one (`SupersedeDocument`).
  - Edits that still apply are kept.
  - Edits whose underlying value changed become stale-edit findings (§6.5).
  - Starting a new packet is always possible, but should rarely be needed.

### 5.6 How this draft was prepared
A **Preparation** summary sits at the top of the attention pane and is also page 1 of the PDF export. It covers:
- the documents found: type, pages, and how each was read (text layer or OCR);
- counts of fields from documents, derived by rules, suggested, edited and missing;
- open decisions and checks;
- the reference data used: TARIC date, exchange rate date and source;
- extractor and model versions.

Each field also has its own trace in the inspector:
- the cited source line(s), with the box highlighted on the page;
- what the other sources say;
- the precedence rule or calculation used;
- for HS codes, the reasoning steps with cited sources (§10.1).

### 5.7 Languages

These are three separate concerns.

1. **UI language.**
   - v1 ships bg and en. Strings live in ICU MessageFormat catalogues (`frontend/src/i18n/<lang>.json`), which handle plural rules (bg, ro, sk and it all differ).
   - The backend sends findings and errors as message keys plus parameters, never as text.
   - Numbers and dates go through `Intl` with the user's locale, so `ro-RO`, `sk-SK` and `it-IT` format correctly automatically.
   - **Adding a language means adding one catalogue file and a reviewed customs glossary. No code changes.** CI fails if a key is missing.
   - Language is a per-user setting, switchable from the top bar.
2. **Document language.** Extraction is language-agnostic: the same prompts read Turkish, Chinese or German invoices. There are no per-language keyword lists or code. The corpus should include several languages.
3. **Declaration country.** This is independent of UI language: a Romanian broker needs the Romanian national format.
   - The draft is a canonical EUCDM model (§11), so another country means a new export adapter plus its code lists, not a rewrite.
   - v1 ships BG415A only.

## 6. Domain model

All entities are Pydantic models with `frozen=True` unless stated otherwise. IDs are strings with a type prefix.

```
Packet ─┬─ SourceFile ── Page ── LayoutLine (text + polygon + token ids)
        ├─ Document  (logical doc: file + page range + type)
        ├─ Observation*   (immutable facts, cite LayoutLines)
        ├─ Suggestion*    (immutable HS/TARIC/reference results, keyed by inputs)
        ├─ Command*       (append-only user decisions)
        └─ → project() → DraftState { draft: ImportDeclarationDraft, findings: Finding[] }
```

### 6.1 Ingest entities
- `SourceFile`: `file_id`, `sha256`, `filename`, `media_type`, `size`, `storage_key`. Files are deduplicated by sha256 across packets.
- `Page`: `page_id = f"{sha256}:{n}"`, plus `width`, `height`, `rotation`, `text_source` (`native` or `ocr`), and a render key.
- `LayoutLine`: `line_id`, `page_id`, `text`, `polygon` (normalised 0–1), `token_ids`. This is the unit that extraction cites.
- `Document`: `document_id = f"{sha256}:{first_page}-{last_page}"`, plus `doc_type`, `type_confidence`, `language`. Its identity is stable across re-runs.

### 6.2 Facts
- Facts use `Observation`, ported as-is from `customs_automation/src/customs_assistant/core/observations.py`. It is content-addressed and frozen, and carries the source polygon, the extractor and its version, and a config hash.
- **Goods rows.** Row observations also carry `row_id`, built with `build_extraction_source_row_id(ExtractionSourceRowIdentity)`. That ID is derived only from source coordinates (document, page, table, row number), **never from text or values**.
- **Field keys.** `field_key` comes from a controlled registry (`draft/field_keys.py`), for example `header.invoice_total`, `header.gross_mass_kg`, `row.quantity` or `row.unit`. Keys name the draft field, not the document: which document a value came from is on the observation, and precedence (§9.2) chooses between documents. Values outside the registry are rejected at write time (in `extract`, since `facts` cannot import `draft`).

### 6.3 Quantity slots

This is how pallets vs pieces is solved. Observations are normalised into **separate slots** before anything is compared:

| Slot | Content | Typical sources |
|---|---|---|
| `packages` | count + kind code (CL017, e.g. PX) + marks | packing list, CMR, B/L |
| `commercial_qty` | value + unit as invoiced | invoice |
| `supplementary_units` | value + unit **required by the TARIC measure** for the code | derived: commercial qty converted to the measure's unit, otherwise a finding |
| `net_mass_kg` / `gross_mass_kg` | Decimal kg | packing list, CMR, B/L, invoice |
| `amount` | Decimal + ISO currency | invoice |

- Unit families come from the ported `measurement_units.py` (pallet is PACKAGES, pcs is COUNT, kg is MASS).
- **A comparison only happens within a slot.** "480 PCS vs 10 PAL" is never a conflict.
- Supplementary units are **never** copied from the commercial quantity unless the units match. The old exporter did this; see `docs/porting.md`.

### 6.4 Draft

The draft is `ImportDeclarationDraft`. It mirrors BG415A / the H1 dataset, using EUCDM data-element numbers in the field metadata (§11).

```python
class DraftField(BaseModel):
    value: Decimal | str | None     # Decimal for numeric kinds, normalised str otherwise
    status: FieldStatus           # auto | check | decision | edited | missing
    decision: FieldDecision

class FieldDecision(BaseModel):
    candidates: tuple[Candidate, ...]      # each: normalized value + observation_ids + source doc type
    chosen_by: Rule | UserCommand | Derived | Default | NoSource
    finding_ids: tuple[str, ...]
```

**Goods lines vs declaration items:**
- **`GoodsLine`** is one per driver row, which is normally an invoice row. Its key is `line_key = row_id`. **All line-level commands target `line_key`.**
- **`DeclarationItem`** is a group of goods lines that share commodity code, origin, preference and procedure. Its identity is the sorted set of its `line_key`s.
  - Grouping is a projection step. It can be turned off per packet with a command.
  - Because edits live on lines, regrouping never orphans an edit.
- Manually added lines get `line_key = "manual-<uuid>"`.

### 6.5 Commands
- Fields: `command_id`, `packet_id`, `actor` (a user id, or `system:<name>` for automatic actions, **never disguised as a user**), `created_at`, `kind`, `target`, `payload`, and `before` (the projected value the user saw).
- **Targets** are field paths:
  - `header.gross_mass_kg`
  - `lines[<line_key>].commodity_code`
  - `documents[<document_id>].type`
- **Kinds (v1):**
  - `SetValue`
  - `ChooseCandidate`
  - `ClearValue`
  - `SetDocumentType`
  - `ExcludeDocument`
  - `SupersedeDocument(old, new)`
  - `AddLine`
  - `RemoveLine`
  - `AcceptSuggestion`
  - `AcceptFinding` (accept as is, with an optional note; it stays on the export cover sheet)
  - `MarkReviewed`
  - `SetGrouping`
  - `Revert(command_id)`
- **Orphaned commands.** If re-extraction removes a command's target (its `line_key` no longer exists), the command is kept. The projection emits an **orphaned-command finding** that offers a re-attach target, matched by `before` value and description. Edits are never silently dropped.
- **Stale commands.** If the current document value differs from `before`, the projection emits a **stale-edit** finding: "you set X; the document now reads Y".

### 6.6 Findings
- Fields: `finding_id = f"{rule_id}:{target}"` (deterministic), `rule_id`, `severity` (blocker, decision, check or info), `targets`, `observation_ids`, `message_key` plus parameters (i18n), `actions` (command templates), and `impact` (an estimate of the value or duty affected).

## 7. The projection

```python
def project(inputs: ProjectionInputs) -> DraftState: ...
# ProjectionInputs = observations + documents + suggestions + reference snapshot + precedence + commands + config
```

It runs in this order. Every step is deterministic, pure and unit-testable.

1. **Documents.** Apply document commands (type, exclusion) to get the active documents.
2. **Slots.** Normalise observations into slots: parse numbers (`ExactCustomsNumber`), units, currencies and countries.
3. **Lines.** Build goods lines from driver rows. Match the rows of other documents (packing list, later B/L) to them by article number, description similarity (character trigrams of the folded text) and equal net mass (`draft/matching.py`). The matcher is deterministic. Several rows may match one line (lots, containers); their weights and package counts are summed per document type. A row that resembles two lines about equally (best minus second best below the margin), or whose description is a total ("TOTAL", "ON 17 PALLETS"), stays unmatched; a sum of several rows on one line from a document type with no more rows than there are lines is marked *check*. Thresholds and the stop list are data (`draft/matching.yaml`).
4. **Precedence.** Choose a value for each slot and field from the **single precedence table** (`draft/precedence.yaml`), per field and document type. A field no document fills takes the declaration template's default (`draft/template.yaml`, `H1 / IM / A`; per-company templates in M4).
5. **Commands.** Apply field commands in order.
6. **Derived values.**
   - shipment totals over partial documents: when no single top-ranked document's gross mass covers the lines' net mass (one packing list per container), the header gross mass and package count are their sum; a header total no document gives is the sum of the lines;
   - invoice-level deductions (discount, rebate, credit note) lower the item prices of that invoice's lines, allocated by line amount (`draft/derived.py`). This one runs on the machine draft before step 5, so a user's edit wins;
   - totals;
   - allocation of freight and insurance to lines;
   - customs value (Art. 70 plus additions): each service line of a service invoice goes into the customs value (up to entry, when the Incoterm leaves it out), the VAT base only (after entry) or neither (`draft/services.py`, `draft/services.yaml`);
   - statistical value;
   - supplementary units from the TARIC measure snapshot;
   - the indicative duty estimate;
   - the indicative VAT base: customs value + duty estimate + service costs after entry (`draft/vat.py`).
7. **Grouping.** Group lines into declaration items: same commodity code and origin (preference and procedure join the key once they exist); masses, packages and item price are summed, and a line without a code or origin stays its own item (`draft/grouping.py`). The BG415A export writes one goods item per declaration item.
8. **Checks.** Run the rule catalogue (§9) to produce findings.

- **Speed.** Target under 50 ms for 200 lines.
- **Commands are applied synchronously.** `POST /commands` returns the newly projected draft. There is no "Recalculate" button.
- **I/O outside the projection.** HS suggestions, TARIC measures and exchange rates are fetched by pipeline stages and passed in as immutable `Suggestion`s and reference snapshots. The projection never does I/O.

## 8. Pipeline and jobs

Each stage is keyed by an input hash and stored in `stage_results(stage, input_hash, version) → output`. The cache is **global, not per packet**: the same file with the same extractor version is never processed twice. Today the cache sits at the provider interface: every OCR and LLM call is stored in `stage_results` per company (`db/stage_cache.py`, the same `Recorder` as the corpus recordings), keyed by everything that determines its answer, so a re-run makes no provider call for unchanged inputs; ingest (PDF parsing) is cheap and recomputed. Failures are isolated per document. A failed document gets `status=failed` plus a finding, and the packet continues.

| Stage | Input key | Output |
|---|---|---|
| `ingest` | file sha256 | pages + render + layout lines. Native text via PDFium (pypdfium2); a vision model reads the page image when the text layer is missing or poor (§8.1). |
| `segment` | file sha256 + segmenter version | documents (page ranges + type) |

**Segmentation** (`extract/segment.py`, docs/decisions/segmentation-2026-10.md). Page-stream segmentation in two steps. The segment model describes every page on its own (`segment_pages.v1`): the type of the document it belongs to, whether it starts with a heading, the printed page number and count, the document's own reference numbers, the issuer and a continuation cue. A page shows its first 45 and last 10 lines; files over 6 pages go in concurrent windows of 6 pages. Code then groups the pages (`extract/boundaries.py`): for each page the cues against the page before are weighed (`extract/segment_rules.yaml`, data) and a sum above the threshold starts a new document; the document's type is a vote of its pages. Documents are contiguous and cover every page once; an answer that misses a page or names an unknown type makes the file one `other` document.
| `extract` | document id + doc type + extractor version | observations with citations |
| `second_look` | document id + key fields + page images + extractor version | for a document read from page images: its key fields read once more by the page reader (§8.1); stored as `.second_reading` observations |
| `reread` | document id + field + page region + extractor version | a focused second look at one field, triggered only by a check (§10.1) |
| `hs_suggest` | description + article + origin + date + suggester version | HS suggestions (company memory → invoice code → bounded HS agent, §10.1). Runs after the reference stage for lines without a valid code (`jobs/enrich.py`); the packet view replays it from the cache and never calls a model. Knowledge lookups are recorded like provider calls (`hs/recorded.py`), so the corpus replays without the database. |
| `reference` | commodity code + origin + date | TARIC measures (duty, supplementary unit), exchange rate |

**Orchestration**
- **Queue.** A Postgres-backed queue (`jobs` table, `FOR UPDATE SKIP LOCKED`, lease plus heartbeat). One async worker process.
- **Concurrency.** Limited per provider.
- **Retries.** Retry with backoff. **Timeouts are derived, not configured separately**: stage timeout = call timeout × attempts + margin. A parent timeout can never be shorter than its child's.
- **Durability.** A crash or restart re-claims expired leases. Nothing lives only in process memory.
- **Events.** Stage completions `NOTIFY` the API, which pushes SSE events (`document.*`, `draft.updated{version}`, `findings.updated`, `hs.suggested`) to the browser. The browser never polls.
- **Re-projection.** After every stage completion and every command, the draft is projected again and a version bumped.
- **A type change re-reads one document.** A `SetDocumentType` whose new type has an extractor marks the document `processing` (the workspace shows it as reading) and queues an `extract_document` job (`jobs/reextract.py`). The job reads the stored file's pages again (the OCR call replays from the cache; segmentation is not repeated), extracts the document's page range with the new type's extractor and saves the new observations next to the old ones. A document a type command ever targeted uses only the observations of the extractor its current type reads with (`draft/documents.py`), so a `Revert` goes back to the first reading without another job.

### 8.1 Reading documents: text layer, OCR and handwriting
- **Native PDFs:** use the text layer via PDFium (pypdfium2). It gives exact text and character coordinates for free, so no OCR is needed.
  - A page uses its own text layer when it has at least 10 words and at most 2% unreadable characters (`ingest/pdf.py`, `TextLayerPolicy`). Otherwise it goes to OCR, like images do.
  - Characters are grouped into words at spaces and into layout lines at PDFium's line breaks. Polygons are normalised to the unrotated crop box; the page's rotation is stored separately.
  - A text layer whose fonts don't map to real characters (control characters, or garbled glyphs) counts as unreadable, so those pages go to OCR.
  - On the corpus (M1 start): 9 of 10 commercial invoices are scans, and 78 of 128 development-packet pages need OCR. OCR is on the critical path.
- **Scans and photos:** OCR through an `OcrProvider` interface. It returns layout lines with polygons, plus confidence per line when the provider gives one.
  - **The page reader is a vision model** (`ingest/vision_ocr.py`, the `ocr` role, `DOCUAI_OCR_MODEL`, default `anthropic:claude-haiku-5-5`; decided 2026-10-28, docs/decisions/ocr-comparison-m1.md). Each page is rendered as PNG at 150 dpi (a photo whose long edge is over 2600 px is scaled to 2000 px) and read in one structured call through the LLM client, so it is recorded and cached like every other call and appears in the trace as the `ocr` stage. The model writes every text line as printed, a table row as one line with its cells separated by " | ", each with a box as fractions of the page.
  - On 76 hand-checked CMRs it reads 82.6 % of the values right against 65.2 % with Mistral OCR (handwriting 68.6 % against 27.5 %); on the development corpus it is about neutral (docs/decisions/cmr-eval-2026-10.md). Mistral OCR, the earlier default, was removed with the switch (rule 6).
- **Geometry and confidence matter as much as the text.** Citations need line- or word-level boxes.
  - The vision model's boxes are estimates: half of its lines sit within 0.6 % of the page height of Mistral OCR's measured box, one in ten is off by 8 % or more. A citation on such a page highlights the right line roughly. A box that is empty or inverted gives the line no polygon, so its citations highlight nothing rather than the wrong place.
  - It gives no confidence, so OCR lines carry none.
- **Handwriting and poor scans** are common on CMRs: weights, plates, stamps. Low-confidence lines, and fields that fail a check, go to the targeted re-read (§10.1): a vision LLM reads the cropped image, and the citation keeps the crop's polygon.
- **Second reading** (`extract/second_look.py`, wired by `jobs/second_look.py`, built 2026-10-28). A plausible misread passes every check, so every document with values read from page images gets one more call to the page reader after extraction: the page images, a zoomed view (300 dpi) around each key value's cited line, and the list of key fields for its type (`extract/second_look.yaml`, data). The model is not shown the first reading and compares nothing; it writes what the page prints for each field. Each answer is an observation of its own under the field's key plus `.second_reading`, citing the first reading's place (facts stay immutable; a type change keeps them). Projection step 2 (`draft/slots.py`) compares the two readings with the same normalisation; a real difference lowers the candidate's confidence (so the field shows *check*) and READ-01 shows both, with "Use the second reading". Document values that are no draft field (a CMR's sender and consignee) get the finding on `documents[<id>].<field>`. A failed or missing second look never fails the document. Measured on the CMR set: wrong values nobody flagged 37 → 26 of 293 (docs/decisions/cmr-eval-2026-10.md).
- **Bake-off in M1, done** (docs/decisions/ocr-comparison-m1.md, docs/decisions/cmr-eval-2026-10.md): Mistral OCR, mistral-medium, Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5 reading page images, measured by downstream field accuracy, handwritten values, box quality and cost. Azure Document Intelligence and Google Document AI are out of scope (docs/open-inputs.md).
- **OCR is not "agentic".** The agentic part is the re-read, which runs when a check flags a problem.

## 9. Coherence checks

### 9.1 Rule catalogue

Checks are a **catalogue**, not procedural code. Each rule is a small pure function registered with:
- `rule_id` and severity;
- the fields it covers;
- its tolerance, read from `checks/tolerances.yaml`, never duplicated;
- an i18n message key;
- suggested actions.

**Initial catalogue (M2):**

| Rule | Check |
|---|---|
| `PKG-01` | Package count disagrees across packing list / CMR / B/L |
| `PKG-02` | Package kind missing or not mappable to CL017 |
| `PKG-03` | A document's package count is implausible on its face: its packages would weigh under `per_package` kg each, it equals its gross mass, or it is shaped like a commodity code (check) |
| `MASS-01` | Gross mass disagrees across documents (tolerance 2%) |
| `MASS-02` | Net mass > gross mass (line or total) |
| `MASS-03` | Σ line gross ≠ header gross (BG rule RBG022) |
| `MASS-04` | A mass is printed in a unit the lexicon can't read; it is never used as kilograms, the printed value is shown on its field |
| `MASS-05` | A document's gross mass is implausible on its face: above what its transport carries (`maximum` per document type), or a whole number shaped like a commodity code, or equal to a code printed in the packet (check) |
| `VAL-01` | Σ line amounts ≠ invoice total (per invoice when several invoices each print one) |
| `VAL-02` | Currency differs across invoice lines/totals |
| `INC-01` | Incoterm requires freight/insurance addition (EXW, FCA, FAS, FOB…) and no amount is present |
| `SVC-01` | A carriage from outside the Union to a place inside it was added to the customs value in full (the part after the border can't be told yet) |
| `SVC-02` | A service whose place can't be told was added to the customs value as a cost before entry |
| `ORG-01` | Origin on invoice ≠ origin on proof of origin |
| `ORG-02` | Preference claimed without a proof of origin for the line (its origin, its invoice) |
| `ORG-03` | Origin text on an invoice not worded as an invoice declaration: not taken as proof (info) |
| `PTY-01` | Declarant/importer EORI missing or malformed |
| `DOC-01` | No transport document |
| `DOC-02` | A TARIC measure condition requires a document (certificate, licence) that isn't in the packet |
| `DOC-04` | A readable file whose OCR or splitting failed (provider error, unexpected error); its documents are not in the draft |
| `DOC-05` | A document was found and typed, but reading its values failed |
| `DOC-06` | The same document twice (same number and date, or same totals and same rows): the later one is not used; or two documents of a type share a number (both used) |
| `CIT-01` | A chosen value is not printed on the line it was read from (the citation check failed) |
| `NUM-01` | A chosen number reads two ways (`22.000`: 22 or 22 000) and none of the document's numbers of its kind (amounts; quantities and masses) settle the decimal separator |
| `READ-01` | A second reading of a scanned page gives another value than the first (§8.1): the chosen value, or a document's own value such as a CMR's consignee (check) |
| `HS-00` | A line has no declarable 10-digit code (none, too short, or an HS suggestion nobody confirmed); "Use suggested code" is the first action when there is one |
| `HS-01` | Printed HS code not valid in TARIC on the declaration date |
| `HS-02` | Code incomplete (6/8 digits) → candidates offered |
| `HS-03` | Info: the line's code was never checked in TARIC (the lookup failed or wasn't made) |
| `SUP-01` | TARIC requires supplementary units that can't be derived |
| `DUTY-01` | TARIC lists duty measures the estimate doesn't compute (anti-dumping, additional duties, additional codes) (info) |
| `LINE-01` | Invoice row without packing-list match (and vice versa) |
| `CMD-01` | Orphaned command (§6.5) |
| `CMD-02` | Stale edit (§6.5) |
| `BLK-01..03` | The three blockers (§2) |

### 9.2 Precedence

There is **one precedence table**, used by both the projection and the UI:
- gross/net mass and packages: packing list > CMR > B/L > invoice
- value, currency, Incoterm and parties: invoice > proforma
- origin: proof of origin > invoice; only the listed types may supply it (`only_listed`), so an A.TR never does. A document-wide origin is a candidate for every goods line.
- transport: CMR / B/L / AWB

The ordering is configurable per company later, in M4.

### 9.3 Flag precision

The share of findings that lead to a change is a tracked metric. A rule whose findings are ignored more than 70% of the time on the corpus gets its tolerance tuned or is removed.

On the corpus it is measured now as precision: the share of raised rules (per packet) that the packet's `expected.json` doesn't forbid, next to the recall of expected findings (`uv run poe corpus` prints both). In use, it will be the share of findings that lead to a command.

## 10. LLM usage

- **One provider interface** (`llm/`). Adapters: Mistral chat completions and OpenAI Responses with strict JSON-schema structured output; Anthropic Messages (official SDK) with the JSON schema in the prompt, because Anthropic's grammar-constrained output refuses the invoice schema as too large (`llm/anthropic.py`). The client validates every answer and asks once more if it doesn't validate. Each pipeline role (ocr, segment, extract, services, hs) is configured as `provider:model` (`DOCUAI_OCR_MODEL`, `DOCUAI_SEGMENT_MODEL`, `DOCUAI_EXTRACT_MODEL`, `DOCUAI_SERVICES_MODEL`, `DOCUAI_HS_MODEL`); `services` reads service invoices (`extract_services`); the corpus gate always scores the decided models (the settings defaults), whatever `.env` chooses for the app; `jobs/providers.py` is the only place adapters are chosen. Further adapters are added only when a comparison needs them.
  - **Structured outputs only:** JSON schema generated from the Pydantic model.
  - The interface **never silently drops a parameter**. An unsupported parameter raises an error.
- **One model per task, set in config:**
  - `segment`: a cheap model;
  - `extract` and `hs`: a strong model.

  The models are chosen by a corpus bake-off: see [docs/decisions/bakeoff-m1.md](docs/decisions/bakeoff-m1.md).
- **Citation-based extraction**, the only path:
  1. The model sees layout text with line ids (`[L12] Total gross weight 1.226,00 kg`).
  2. It returns values that cite line ids and the exact substring.
  3. Code checks that the substring is really in the cited line and attaches its polygon.
  4. If the check fails, the value is kept but its confidence is lowered and a `check` finding is raised.
  5. Tables cite row ids.
- **Prompts are versioned files** (`llm/prompts/extract_invoice.v3.md`). `extractor_version` = hash(prompt + schema + model). Prompts never mention specific past packets or suppliers.
- **Record and replay.** At the provider interface, every call is keyed by (model, prompt hash, schema hash, input hash), and the response is stored. Tests and CI run in replay mode. Determinism comes from caching and replay, not from `temperature=0`.

### 10.1 Agentic where it pays, workflow everywhere else

The application is a **deterministic workflow with LLM steps, not a free agent loop.**

Autonomy comes from:
- no gates (§2);
- citation-checked extraction;
- precedence defaults;
- company memory.

It does not come from letting a model decide the process. A fixed workflow gives:
- the same kind of trace for every packet;
- runs that can be reproduced on the corpus with record and replay;
- parallel extraction per document, which is what makes it fast;
- predictable cost.

**Bounded agents** are used only where the task is open-ended research. Each has a fixed tool set, a step and time budget, and structured output, and every step is written into the trace:

| Agent | Trigger | Tools | Output |
|---|---|---|---|
| HS classifier | a line without a valid, confirmed code | search the nomenclature (CN + TARIC on the declaration date), read section/chapter notes and explanatory notes, search BTI, look up company memory, check TARIC measures | top 3 codes, each with the nomenclature path, reasoning and cited sources |
| Targeted re-read | a catalogue rule suggests an extraction error (e.g. Σ lines ≠ invoice total, or a citation failed to verify) | a higher-resolution page crop, the layout lines of that region | new observations for that field, with citations |

- **Re-reads are triggered only by catalogue rules**, never by special cases.
- **Their results are ordinary observations**, and the projection decides between them as usual.
- **Later (M4+):** agents that act outward, such as drafting an email asking the supplier for a missing CMR. These are always suggestions; the user sends them.

**RAG is for customs knowledge, not for the packet:**

| Source | Access |
|---|---|
| packet documents | the whole document in context, with line ids (no retrieval) |
| CN nomenclature, section/chapter notes, explanatory notes, BTI, classification regulations | RAG, cited by id: Postgres full-text search plus meaning search over multilingual vectors (pgvector, HNSW), merged by reciprocal rank (`jobs/hs_knowledge.py`). Vectors come from a local model (`hs_embedding_model`, paraphrase-multilingual-MiniLM-L12-v2 through fastembed), filled by `poe hs-embed`. |
| TARIC measures, duty rates, supplementary units, exchange rates, code lists | exact lookups (API or synced tables), never RAG |
| company memory | exact lookup (supplier + article), then similarity on the description. Built so far: package kinds, a printed term folded and looked up exactly (`draft/memory.py`, table `company_memory`, passed to `project()` as `ProjectionInputs.memory`) |

### 10.2 Trace and error attribution

The trace is **data, not logs**.
- **Every LLM and OCR call is stored**, in the same store as record and replay: provider, model, prompt and schema hashes, input, output, latency and cost.
- **Every observation links** to the call that produced it (`call_id`) and to the layout lines it cites.
- **Every layout line keeps** its OCR text, polygon and confidence.
- **The HS agent stores every step:** tool, arguments, result ids and reasoning.

For any value in the draft, the chain is:
1. page region
2. OCR line (text, confidence)
3. LLM call (cited line ids, raw output)
4. citation check
5. normalisation
6. precedence or rule
7. commands
8. final value

**Two viewers read the same data:**
- **User:** the inspector. Citations (document, page, highlighted box), the other sources, and the rule used.
- **Developer:** a trace view at `/debug/packets/{id}`, admin only.
  - It shows the page image with every OCR line overlaid, coloured by confidence.
  - Clicking a line shows its text and the observations citing it.
  - Clicking a field shows the whole chain, including the raw LLM call.

**Automatic error attribution.** When a user corrects a value, the system works out where the error came from:

| Signal | Attribution |
|---|---|
| the corrected value is in the OCR text of the cited or nearby lines | extraction error (wrong line chosen, or misread) |
| the corrected value is visible on the page but not in the OCR text | OCR error |
| the cited line doesn't contain the extracted value | hallucination (the citation check flags this when it happens) |
| the right value was extracted, but another one was chosen | precedence or rule error |
| the value isn't in any document | missing data, not an error |

Counts per category per extractor version show which component to improve. An admin action, **"Save as test case"**, turns a corrected packet into a draft corpus packet (with the company's consent, anonymised).

How it works today (`draft/attribution.py`, pure; served by `jobs/attribution.py`):
- It runs on read over what is stored: each field whose effective `SetValue` or `ChooseCandidate` changed the machine value, with the machine's candidates and rule, the observations' cited lines and the pages' text. No model call and no regex: the corrected value is looked for by normalising the words of each line with the projection's own `normalize_value`.
- Order: a candidate holds the corrected value → **precedence or rule**; the corrected value is in the cited line → **extraction**; the chosen observation's cited line doesn't hold its value → **hallucination**; the value is on a nearby line (±3) or elsewhere in the packet → **extraction**; the machine value was an HS suggestion → **suggestion** (the HS suggester's error); a rule (sum, template default) made it → **precedence or rule**; a document on an OCR page gave the field → **possibly OCR** (only a second read of the page can confirm it); otherwise → **missing data**.
- Admins see a packet's corrections on `/debug/packets/{id}` and the counts per extractor version over the kept packets on `/debug/attribution`. Nothing is stored, so the counts cover the packets still kept (§17).
- "Save as test case" (`jobs/save_case.py`) writes `corpus/packets/<name>/` (`DOCUAI_CORPUS_ROOT`): the files renamed `01.pdf`…, `expected.json` from the draft after the user's commands (status `draft`, party fields ignored, findings empty) and `notes.md`. Anonymising and recording a replay run stay manual steps.

## 11. Declaration model and export

`ImportDeclarationDraft` follows the BG415A XSD (`MISV 5.07`). Field metadata carries the **EUCDM 12-digit DE numbers** from the old `field_catalog.py`, with its known errors fixed (see `docs/porting.md`).

**Header**
- LRN (`^\d{15}H[09]\d{5}$`);
- declaration type and additional type;
- invoice currency and total;
- total gross mass (= Σ items);
- total packages;
- declarant (EORI required), importer, exporter, seller, buyer, representative;
- lodging office (CL141);
- transport: mode at border and its nationality, inland mode, arrival means;
- location of goods;
- delivery terms (Incoterm + place);
- country of dispatch;
- nature of transaction;
- transport documents (N730…), supporting documents (N380…), previous documents.

**Item**
- description;
- CN/TARIC code (HS6 / CN2 / TARIC2) plus additional codes;
- preference;
- origin and preferential origin (both can be present);
- procedure: requested, previous, and additional ×n;
- gross mass, net mass, supplementary units;
- packaging ×n (count, CL017 kind, marks);
- item price;
- valuation method plus additions and deductions;
- statistical value;
- item documents.

**Exports**
- **Adapters:** `export/bg415a/` (XML writer + XSD validator + bundled XSDs, ported and fixed), `export/excel.py`, `export/pdf.py`.
- **XML preview** (`export/bg415a/preview.py`, `GET /api/packets/{id}/export/preview`): the declaration the writer would write, as sections of rows (message, header, parties, shipment, one per goods item with each of its lines). Each row has the BG415A element, the value as written (the writer's own formatting), its source (a draft field with its path, a company setting `export.*`, the LRN, the template, calculated, generated, or a document) and its status from the export gaps. A goods item's combined values are calculated and read-only; its lines keep their own paths, so an edit goes to one line.
- **Duty in the XML.** The XML carries no duty values; MISV computes duty. The in-app duty figure is an **estimate** and is labelled as one.
- **Code lists** (CL017, CL141, NL0001, NL0005, NL0087, NL0093, NL0102, CL231) are **reference data**, versioned under `reference/codelists/`. The old repo has no list values, so they are built from public sources (§17.1).

## 12. Tech stack

**Backend**
- Python 3.12, FastAPI, Pydantic v2.
- SQLAlchemy 2 (async) + asyncpg, Alembic migrations.
- PostgreSQL 16 for data, the job queue, LISTEN/NOTIFY, and pgvector (the customs knowledge index for the HS agent).
- fastembed (ONNX runtime) for local multilingual embeddings of the HS knowledge; no provider, no key.
- PDFium (pypdfium2) for the text layer and page rendering; Pillow for images. Both permissively licensed (PyMuPDF, AGPL, was replaced in M1).
- A vision model (Claude Haiku 5.5) as OCR for scans and photos.
- lxml for XML/XSD.
- openpyxl and reportlab for exports.

**Frontend**
- React + TypeScript + Vite.
- TanStack Query; React Router for routes.
- react-intl (ICU MessageFormat catalogues), lucide-react icons, self-hosted Inter and JetBrains Mono (`@fontsource`).
- PDF.js (`pdfjs-dist`) with a polygon overlay layer.
- API types generated from FastAPI's OpenAPI (`openapi-typescript`). **Frontend shapes are generated, never hand-written**, so they can't drift.

**Tooling**
- `uv` (workspace at the repo root, `backend/` is the member), `ruff`, `mypy --strict`, `import-linter`.
- `poethepoet` is the task runner (`uv run poe <task>`); it works on Windows, so there is no `make`.
- pytest + pytest-asyncio.
- Vitest, Playwright.
- ESLint (typescript-eslint; the `style` prop is banned with `no-restricted-syntax`) and Stylelint (no raw colours or `!important` outside `tokens.css`).

**Runtime and storage**
- Runtime: `docker compose` (postgres, api, worker, web).
- File storage: a `Storage` interface. Local disk in v1, S3-compatible later.

## 13. Repository layout and dependency direction

```
customs-draft/
  backend/src/docuai/
    core/        ids, Decimal money/quantity types, units, countries, settings, errors      (budget 2k)
    llm/         provider interface, adapters, record/replay, prompts/                       (2k)
    ingest/      storage, pages, text layer, OCR, layout lines                               (1.5k)
    extract/     segmentation, per-doc-type schemas, citation verification → observations    (2k)
    facts/       Observation, Suggestion, layout (files, pages, lines), repositories         (1k)
    draft/       field registry, slots, matching, precedence, commands, model                (3k)
    checks/      rule catalogue, tolerances                                                  (1.5k)
    projection/  project(): runs the draft steps, then the checks (§7)                       (0.5k)
    db/          engine, ORM tables, Alembic migrations                                      (1k)
    accounts/    companies, users, argon2id passwords, server-side sessions, admin CLI       (0.5k)
    hs/          suggestions: company memory, TARIC validation, BTI retrieval, LLM           (2k)
    reference/   TARIC measures, exchange rates, code lists (snapshots by date)             (1.5k)
    export/      bg415a/, excel, pdf                                                         (2k)
    jobs/        queue, worker, stages, events                                               (1.5k)
    api/         FastAPI routers (thin), SSE, auth                                           (1.5k)
  backend/tests/
  frontend/src/  app/, inbox/, workspace/ (attention, draft, inspector, viewer), ui/ (shared components), design/ (/design page), api/ (generated), i18n/, styles/tokens.css, format.ts
  corpus/        packets/<id>/{files/, expected.json, notes.md, recordings/}
  docs/          porting.md, test-packets.md, decisions/
```

Budgets are in lines of code. The total target for the v1 backend is about 20k.

**Allowed imports** (enforced by `import-linter`):

```
api → {jobs, accounts}
jobs → {projection, ingest, extract, hs, reference, export}
projection → {checks, draft}
{ingest, extract, hs, reference, export} → draft → facts → core
checks → draft (model and field keys only) · llm ← {ingest, extract, hs}; jobs only wires llm
{facts, jobs, accounts} → db → core · nothing imports api
```

`jobs` is the composition root: it builds providers and clients (`jobs/providers.py`) and passes them to the stages, but only `ingest` (the page reader, §8.1), `extract` and `hs` call models. `ingest` joined them on 2026-10-28, when OCR became a vision-model call.

`project()` lives in `projection/`, not in `draft/`, because step 8 runs the checks and the checks read the draft model. Keeping it in `draft/` would make `draft` and `checks` import each other.

**Thin routes.** Routes validate input, call one service function and return a response model. No business logic lives in `api/`.

## 14. Testing

1. **Unit.** The projection, rules, slots, the matcher and number parsing. They are pure and fast, and make up the bulk of tests.
2. **Corpus.** These are the specification: the 10 real packets (7 for development, 3 held out) plus synthetic packets, each with `expected.json` giving expected field values, expected findings, and findings that must *not* appear. See `docs/test-packets.md`.
   - CI runs them in replay mode and reports field accuracy, finding precision and recall, and time-to-draft.
   - **CI fails if the score drops against `main`.**
   - The format is in `docs/test-packets.md`.
3. **Live corpus run** (manual or nightly). Real providers, recordings refreshed, and a score diff report.
4. **E2E** (Playwright): drop a packet, the draft appears, change a document type, edit a value, export. Built so far: one smoke test (`frontend/smoke`, `uv run poe web-smoke`, in CI): sign in, drop the synthetic `syn-basic-fca`, the worker drafts it from replayed recordings (`tools/e2e_stack.py`, own database `docuai_e2e`), the goods lines and the attention queue show, the XML review opens and the BG415A file downloads.

**Snapshots** are never updated just to make a test pass. A score-report diff has to justify every change to an expected value.

**Baseline.** Each corpus packet is also scored once against the old app's export. The new app replaces the old one when it scores at least as well (end of M3).

## 15. Lessons from customs_automation

Each lesson maps to a rule above.

| What happened there | Rule here |
|---|---|
| About 15 shapes of a goods line; edits re-applied by 12+ functions after every recompute; re-extraction dropped edits | Rules 1–3; commands target stable `line_key`s; orphaned or stale edits become findings |
| Extraction was about 1 part LLM to 4–6 parts regex and patch-up code, with supplier- and product-specific branches | Rules 4–5; citation verification instead of repair passes |
| Tests ran the regex path while production ran LLM-only | Corpus in replay mode on the production path; one path |
| Three extraction paths and two decision paths behind flags; legacy UI still routed | One path; delete, don't flag |
| Precedence defined in three places that disagreed | One `precedence.yaml` |
| Supplementary units copied from the commercial quantity | Separate slots; supplementary units come from the TARIC measure |
| One JSON blob per job, rewritten whole; threads with private event loops; in-memory state lost on restart | Per-stage results in tables; durable queue; one async worker |
| 120 s outer timeout vs 180 s per-document timeout | Derived timeouts |
| Automatic confirmations recorded as actor "reviewer" | `system:*` actors, never disguised |
| Wizard with gates swinging between too loose and stuck | Findings instead of gates; three blockers only |
| 14k-line `main.py`, 18k-line route file, business logic in routes | Thin routes; 500-line file cap; import contracts |

## 16. Milestones

| | Scope | Exit criteria |
|---|---|---|
| **M0 Foundations** | Scaffold; CI (ruff, mypy strict, import-linter, file-size and regex checks, pytest, vitest); compose; DB schema v1 with `company_id`; username/password auth; Observation/Command/Finding/Draft models; projection skeleton; tokens + `/design` page; corpus format + the 10 real packets | CI green; `project()` runs on hand-written facts; 10 real packets with expected.json (7 dev / 3 holdout) |
| **M1 Minimal end-to-end** | Drop invoice → ingest → extract → draft header + lines → workspace with inspector evidence; SSE live fill; OCR and model bake-off (§8.1); trace store and debug view (§10.2) | Invoices from the 10 packets produce drafts; every value highlights its source; drop-to-draft < 60 s |
| **M2 Packet coherence** | Packing list, CMR/B/L, tier-2 documents (§4.1); merged-PDF segmentation; line matching; precedence; rule catalogue; attention queue; commands incl. orphaned/stale handling; synthetic packet generator | 10 real + ≥ 20 synthetic packets; finding precision measured; no lost edits across re-extraction (property test) |
| **M3 Declaration** | HS suggestions, TARIC validation, supplementary units, valuation, duty estimate, BG415A XML + Excel + PDF | XML validates on all corpus packets that have the mandatory data; corpus score ≥ old app → switch over |
| **M4** | Company memory beyond HS, email intake, phone capture PWA, per-company precedence | — |

## 17. Decisions and open questions

**Decided (2026-10-15):**

| Topic | Decision |
|---|---|
| Name | **DocuAI** |
| Tenancy | MVP for 1–3 companies. `company_id` on every row from day one. |
| Corpus | The 10 real packets available now (7 development, 3 holdout), plus synthetic packets and pilot corrections (`docs/test-packets.md`) |
| Retention | Packets are kept 4 days. Corpus packets are kept permanently, anonymised. |
| Auth | Username and password: passwords hashed with argon2id, server-side sessions, users created by an admin, no self sign-up |
| Hosting | One VPS for the pilot, running everything in `docker compose` (postgres, api, worker, web). Kept portable for a later move: stateless containers, Postgres, and a storage interface that can switch to S3-compatible storage. |
| Code lists | Built from public sources, with no MISV specification package available (§17.1) |
| HS knowledge | BTI, legal notes and CN explanatory notes are indexed. WCO explanatory notes are indexed too, for the demo and evaluation (§17.2). |
| Providers (2026-10-16) | Documents may go to Mistral, OpenAI and Anthropic (2026-10-19); no EU-only requirement for the prototype. Azure Document Intelligence and Google Document AI are out of scope; LlamaParse may be tried later. |
| PDF library (2026-10-16) | No AGPL dependencies: PDFium (pypdfium2) instead of PyMuPDF. |

### 17.1 Code lists without the MISV specification package

BG415A requires some fields to hold codes from official lists. MISV rejects an XML whose codes aren't on those lists. The old repo only referenced the list ids: its XSDs contain no allowed values, and it accepted any two characters as a package kind.

The plan is to build them under `reference/codelists/`. Each list is a versioned file recording its source and retrieval date.

| List | Source |
|---|---|
| package kinds (CL017) | UN/ECE Recommendation 21 (public) |
| countries, currencies | ISO 3166 / ISO 4217 |
| customs offices (CL141) | EU Customs Office List (public, European Commission) |
| procedure, additional procedure, transport mode, valuation and preference codes | UCC Delegated Regulation Annex B and TARIC guidance (public) |
| document and certificate codes (N380, N730, N851, C640 …) | TARIC certificate types and measure conditions (public) |
| Bulgarian national (NL) lists | Customs Agency website or helpdesk, plus **codes taken from declarations you have already submitted and had accepted** |

**v1 scope.** Seed only the codes the v1 scope needs: H1 import, common package kinds, the Bulgarian offices, and the common document codes. A code that isn't in a list raises a `check` finding; it doesn't block. Lists grow as pilot packets need them.

### 17.2 HS knowledge sources and licences

| Source | In old repo | Licence | Use |
|---|---|---|---|
| EU BTI rulings (EBTI) | `data/bti.duckdb`: 1,018,354 rulings, of which 121,863 are valid; 52% German, 15% French, 12% English | public | Index the valid rulings, plus invalid ones from the last 5 years as weaker evidence. This needs a multilingual embedding model. About 0.5 GB of vectors, which fits the VPS. |
| HS section and chapter legal notes | inside `customs_hierarchy.json` | part of the nomenclature (published in the CN regulation) | index |
| CN explanatory notes | loaded by `classification/context.py` | free (EU Official Journal) | index |
| WCO HS explanatory notes | `customs_hierarchy.json` (9.8 MB, parsed from a PDF by `data/hs_notes/parsers.py`; the text has encoding damage) | **WCO copyright; commercial use generally needs a licence** | **Demo and evaluation only** (decided 2026-10-18: the copy was given to us without a licence). Indexed with the other sources, re-parsed with the encoding fixed, and tagged `licence: wco` so citations name it. The corpus is scored once with and once without it, to measure whether it improves HS suggestions. If it does, a licence is bought before any customer uses it; if not, it is deleted. |
| TARIC goods nomenclature | not in the old repo | European Commission, TARIC consultation (`ec.europa.eu/taxation_customs/dds2/taric`): reuse allowed with acknowledgement of the source under the Commission's reuse policy (Decision 2011/833/EU), "© European Union" | One published chapter tree per chapter and date, read as data (never run) and recorded like every call (`reference/nomenclature.py`, `TaricClient.chapter`). Lists a code's declarable children and their texts for completion (HS-01/HS-02) and for the HS suggester (decided 2026-10-20). |
| Supplementary units (measure 109) | not in the old repo | UK Trade Tariff (XI), public sector information under the Open Government Licence v3.0: free, commercial use allowed with attribution ("Contains public sector information licensed under the Open Government Licence v3.0") | Read per code and date (`reference/supplementary.py`), because the EU TARIC web service doesn't return measure 109. Measure conditions (the documents they require) come from the same service (`reference/conditions.py`), because the EU web service returns none. Replace with EU TARIC bulk data when available (decided 2026-10-18). |

Each knowledge source is registered with its licence, and can be turned off in config without code changes (`DOCUAI_HS_SOURCES_OFF`). Citations always name their source. The HS agent still works with the WCO notes switched off, using legal notes, CN notes and BTI, though with somewhat weaker reasoning.

**Open:** none blocking. (Decided 2026-10-16: no AGPL dependencies; PyMuPDF was replaced by PDFium.) The remaining work is collecting the Bulgarian NL lists (§17.1). (Decided 2026-10-18: WCO explanatory notes only for the demo and an A/B test on the corpus; a licence is bought before customer use if they help.)
