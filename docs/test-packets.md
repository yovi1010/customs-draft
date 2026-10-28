# Test packets (corpus)

The corpus is the specification. A change that makes the corpus score worse doesn't merge.

## Layout

```
corpus/expected.schema.json   JSON Schema for every expected.json
corpus/packets/<packet-id>/
  files/            original documents (anonymised; kept out of git until they are)
  reference/        the filed declaration, duty calculation and similar answers (never fed to the pipeline; kept out of git)
  expected.json     what the draft must contain
  notes.md          what this packet tests and where it came from
  recordings/       recorded LLM/OCR responses for replay (generated)
```

`<packet-id>` is short and descriptive, e.g. `tr-valves-fca-pallets`, `cn-textiles-bl-merged-pdf`.

## expected.json

```json
{
  "packet": "tr-valves-fca-pallets",
  "status": "draft",
  "split": "development",
  "declaration_date": "2026-10-01",
  "documents": [
    {"file": "invoice.pdf", "pages": "1-2", "type": "commercial_invoice"},
    {"file": "invoice.pdf", "pages": "3", "type": "packing_list"},
    {"file": "cmr.jpg", "type": "cmr"}
  ],
  "header": {
    "invoice_currency": "EUR",
    "invoice_total": "48320.00",
    "incoterm": "FCA",
    "gross_mass_kg": "1226",
    "packages_count": "10",
    "packages_kind": "PX",
    "country_of_dispatch": "TR"
  },
  "lines": [
    {"match": {"description_contains": "Ball valve"}, "quantity": "240", "unit": "PCE",
     "net_mass_kg": "980.5", "amount": "18240.00", "commodity_code": "8481808190", "origin": "TR"}
  ],
  "findings": {
    "must": ["PKG-01", "INC-01"],
    "must_not": ["MASS-01"]
  },
  "ignore": ["header.declarant_eori"]
}
```

**Rules**
- **`status`.** `draft` means pre-filled (by a person or an agent reading the documents) and not yet checked by a broker. A draft is never ground truth: it is not used to accept or reject a change. A broker sets `verified`.
- **`split`.** `development` packets may be looked at while tuning; `holdout` packets are scored only at the end of a milestone (see below).
- **Field names are the draft field registry names** (`backend/src/docuai/draft/field_keys.py`). The schema lists them, and a gate fails if the two drift apart.
- **Values are strings, normalised.** Decimals use `.`, no thousands separators, codes have no spaces, masses are in kg.
- **Lines are matched by `match`, not by position.** Supported matchers: `description_contains`, `article_no`, `row` (1-based, last resort).
- **Fields in `ignore`** (`header.<field>` or `lines.<field>`) are not scored. Use it for values a human must supply, and for party identifiers until the packet is anonymised.
- **HS codes** are scored separately: exact 10 digits, 8-digit prefix, 6-digit prefix.
- `uv run poe corpus-check` validates every packet (it is part of `uv run poe gates`).

## Score

| Metric | Meaning |
|---|---|
| field accuracy | % of expected header + line fields that match exactly after normalisation |
| document type accuracy | % of expected documents (file + page range) found with the expected type |
| boundaries | where documents start inside a file (page 1 not counted): found / extra / missed, and files whose page ranges are all as expected |
| finding recall | % of `must` findings raised |
| finding precision | 1 − (raised `must_not` findings / raised findings) |
| HS@10 / HS@6 | % of lines whose top suggestion matches at 10 / 6 digits |
| time to draft | wall-clock from drop to first complete projection (live runs only) |

`uv run poe corpus` runs every development packet through the production pipeline (`jobs/pipeline.py`) in replay mode and writes `corpus/report.json` (git-ignored: it holds document values).
- `uv run poe corpus --holdout` scores the holdout packets instead (end of a milestone only).
- `uv run poe corpus-record` calls the providers and refreshes `recordings/` (needs API keys; recordings are git-ignored like `files/`). One exception: the LLM recordings of the synthetic `syn-basic-fca` are committed, because the end-to-end smoke test (`uv run poe web-smoke`) replays them in CI. Commit them again when a prompt change makes them stale (re-record with `uv run poe corpus-synthetic --live --packet syn-basic-fca`).
- `uv run poe corpus --save-baseline` writes `corpus/baseline.json` (scores only, committed). A later run fails when a packet's field accuracy drops below it.
- A packet without recordings reports `not_recorded`; it is never scored as zero and never called live by accident.

## Anonymising
- **Replace:** company names, addresses, EORI/VAT numbers, person names and bank details. Use consistent fake values within a packet (the same fake EORI everywhere it appears).
- **Keep:** amounts, quantities, weights, units, HS codes, countries, Incoterms and layout. These are what we test.
- **Scans:** redact by drawing boxes, not by retyping.

## Working with only 10 real packets

1. **Real packets: all 10.** A broker writes `expected.json` for each one once. That file is the ground truth.
2. **Holdout: 3 of the 10.** Never look at them while tuning prompts or rules. Score them only at the end of each milestone. This protects against quietly tuning the system to the other 7.
3. **Synthetic packets** (from M2). A generator (`tools/synth/`, `uv run poe synth`) renders invoices, packing lists, CMRs, certificates of origin, A.TRs and freight invoices as PDFs, and as degraded "scans", from a YAML spec with known ground truth (`corpus/synthetic/specs/`). The rendered packets (`corpus/synthetic/packets/`, committed) get an `expected.json` derived from the spec by precedence, and are scored with `uv run poe corpus-synthetic` against their own baseline.
   - 20 packets cover: pallets vs bags, EXW with and without freight, CIF, origin mismatch, A.TR, merged PDF, German and Turkish documents with `1.234,56` numbers, scanned invoice and CMR, mass and package disagreements, no transport document, a credit note, five matched lines, a total mismatch, tonnes on one line, no packing list.
   - They are a cheap way to cover each rule: pallets vs pieces, EXW without freight, origin mismatch, merged PDFs, other languages, handwriting-style fields.
   - They can also contain deliberate inconsistencies.
   - They test logic and layout variety, but they don't replace real packets, and they're scored separately.
4. **Pilot corrections.** Use "Save as test case" (ARCHITECTURE.md §10.2) to turn a corrected pilot packet into a candidate corpus packet, with the company's consent, anonymised.
   - An admin finds it on the packet's debug view (`/debug/packets/<id>`). It writes `files/`, `expected.json` (status `draft`) and `notes.md`, which lists the corrections and their attribution.
   - It does not anonymise, fill in `findings` or write `recordings/`: do those by hand (and with `poe corpus-record`) before the packet is committed.
5. **The old repo.** Repros that describe real documents (`docs/porting.md`, "Harvest as data") are recreated as synthetic packets.

A synthetic set must never make up for a drop on the real packets. The real-packet score is reported on its own.
