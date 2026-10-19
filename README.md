# DocuAI

Drop a customs document packet and get an import declaration draft in under a minute. Every value is linked to its source document, and the few things that need a human are highlighted.

It is a helper for customs brokers and trade compliance officers, not a compliance gate.

**Status:** milestones M0–M2 done, M3 (the declaration) mostly built: drop → read → draft → BG415A XML, Excel and PDF works end to end. Before switch-over: the M3 exit checks (holdout packets, comparison with the old app) and the broker checks in [docs/open-inputs.md](docs/open-inputs.md). Repository folder: `customs-draft`, the working name before the product was named.

- [ARCHITECTURE.md](ARCHITECTURE.md): product principles, engineering rules, domain model, pipeline, milestones
- [DESIGN.md](DESIGN.md): design system (tokens, status meanings, components, formatting, voice)
- [CLAUDE.md](CLAUDE.md): rules for coding agents, and every command
- [docs/porting.md](docs/porting.md): what we take from the previous app (`customs_automation`) and what we leave behind
- [docs/test-packets.md](docs/test-packets.md): the corpus format and how it is scored
- [docs/decisions/](docs/decisions/): model, OCR and retrieval comparisons, with their numbers
- [docs/open-inputs.md](docs/open-inputs.md): what still needs a person (broker checks, keys, decisions)

Successor to `customs_automation`. That repo stays frozen as a read-only reference until this one passes it on the corpus (milestone M3).

## How DocuAI decides

This section is the reference for how every value in the draft is found or calculated. The numbers and lists live in rule files (YAML), named below; the code only applies them. Anything marked *verify* is waiting for a broker's confirmation ([docs/open-inputs.md](docs/open-inputs.md)).

### The ground rules

- **Models read, code decides.** A language model only reports what is printed on a document, with the line it is printed on. Choosing between documents, arithmetic, unit conversion, currency conversion and every check is plain code, the same answer every time.
- **Every value has a source.** A value comes from a document (with the page and the box it is printed in), from a rule (with the rule's name and its inputs), from a suggestion, from the declaration template, or from the user. The inspector shows which.
- **Nothing blocks the draft except three blockers** (no readable file, no invoice-like document, no goods lines). Everything else is a finding: *decision* (sources disagree or something must be chosen), *check* (please look), or *info*. Findings never stop the export; open ones are listed on the PDF cover sheet.
- **User edits always win.** An edit is stored as a command, never mixed into the documents' facts, and re-applied on top of the machine draft every time.
- **Dates.** Every lookup (TARIC, exchange rates, supplementary units) uses the declaration date: the date the packet was created in the app.

### Reading the documents

1. **Text.** A PDF page with a real text layer (at least 10 words, at most 2% unreadable characters) is read directly, with exact positions. Other pages, scans and photos go to OCR (Mistral OCR).
2. **Splitting and type.** One model call per file splits it into documents and gives each a type from the registry ([document_types.yaml](backend/src/docuai/draft/document_types.yaml)). The type decides how much is extracted: tier 1 (invoices, packing lists, transport documents) in full; tier 2 (proofs of origin, A.TR, freight and insurance documents, transit, certificates) key fields only; tier 3 (analyses, data sheets, other) classified and stored, not extracted.
3. **Extraction.** One model call per document, with the prompt for its type ([backend/src/docuai/llm/prompts/](backend/src/docuai/llm/prompts/)). The model copies values exactly as printed and cites their line. Code checks the value is really in that line; if not, the value is kept with low confidence and marked *check*.
4. **Normalisation (code).** Numbers are parsed with the document's own decimal separator, units mapped to UN/ECE codes (kg, t, pallets, bags…), currencies to ISO 4217, country names in any language to ISO 3166 codes (CLDR data). A name or unit that isn't known stays as printed and is not guessed.

### Choosing between documents (precedence)

When several documents give the same field, one table decides ([precedence.yaml](backend/src/docuai/draft/precedence.yaml)):

| Fields | Order (first wins) |
|---|---|
| Gross and net mass, package count and kind | packing list → CMR → bill of lading / waybills → invoice |
| Value, currency, Incoterm, parties, row amounts, quantities, descriptions | commercial invoice → proforma |
| Origin | EUR.1 → EUR-MED → origin declaration → certificate of origin → invoice (only these types) |
| Country of dispatch | CMR → B/L → waybills → invoice |

If lower-ranked documents disagree with the chosen value, the field is marked *decision* and every source's value is shown, so the user can pick another with one click. A chosen value read with less than 0.80 confidence is marked *check*.

### Goods lines and masses

- **Goods lines** come from the rows of the invoice (or the proforma when there is no invoice). Rows of other documents (packing lists, later bills of lading) are matched to them by article number, description similarity and equal net mass. Several matched rows (lots, containers) are summed per document type.
- **Rules for missing row values** (each recorded with its lineage, [extract/builder.py](backend/src/docuai/extract/builder.py)):
  - an invoice with a single goods row: the row takes the invoice's total gross mass, net mass and package count;
  - a quantity in a mass unit (kg, t) is the row's net mass;
  - a quantity in a packaging unit (bags, pallets) is the row's package count;
  - an origin stated once for all goods applies to every row.
- **Shipment totals** ([derived.py](backend/src/docuai/draft/derived.py)): when the documents for the gross mass are partial (one packing list per container), the header totals are their sum. A header total no document gives is the sum of the lines.
- **Checks:** net mass above gross mass (MASS-02), gross mass differing between documents by more than 2% (MASS-01), lines not adding up to the header gross mass (MASS-03, Bulgarian rule RBG022), package counts differing (PKG-01). Tolerances: [tolerances.yaml](backend/src/docuai/checks/tolerances.yaml).

### Origin

- **Where origin comes from.** Only proofs of origin and the invoice may give a line's origin, in this order: EUR.1, EUR-MED, origin declaration (statement on origin), certificate of origin, then the invoice. A proof of origin that names one country for the whole document gives that origin to every line.
- **An A.TR is never a proof of origin.** It proves that the goods are in free circulation in the EU–Turkey customs union, which gives a duty exemption, but it says nothing about where the goods were made.
- **Disagreement.** When the proof of origin and the invoice give different countries, the proof wins, the line is marked *decision* and ORG-01 explains it.
- **Preference** (duty estimate only, [duty.yaml](backend/src/docuai/draft/duty.yaml)): the EU–Turkey preference (TARIC measure type 106) applies only with an A.TR in the packet; a tariff preference (142) only with an EUR.1, EUR-MED or origin declaration. Otherwise the third-country duty (103) is used.
- *Verify:* whether the filed origin should be the country (DE, BE) or "EU" for EU-origin goods coming back through Turkey; ORG-02 (a preference without a proof of origin) is being added.

### HS / TARIC codes

1. **A printed code wins.** The code the invoice prints for the row is used as printed.
2. **TARIC check on the declaration date** (EU TARIC web service, [reference/completion.py](backend/src/docuai/reference/completion.py)):
   - a 10-digit code that TARIC knows and that is declarable: *valid*;
   - a 6- or 8-digit code with exactly one declarable 10-digit code under it: *completed* to that code, with lineage;
   - several declarable codes under it: the line is marked *decision* and the candidates are offered (HS-02);
   - a code TARIC doesn't know or that isn't declarable on that date: *decision* (HS-01).
3. **Suggestion when no valid code exists** ([hs/suggest.py](backend/src/docuai/hs/suggest.py)). A fixed workflow, not a free agent:
   1. search the customs knowledge (EU section and chapter notes, CN explanatory notes, WCO explanatory notes, BTI rulings) by words and by meaning (multilingual vectors, so English descriptions also find German and French rulings);
   2. the model names up to 3 candidate headings, citing the passages;
   3. code asks TARIC which 10-digit codes are declarable under them on the date; a candidate with none (an outdated or invented code) is widened 8 → 6 → 4 digits;
   4. the model ranks up to 3 of those codes, citing passages and saying what would make another code apply;
   5. code keeps only codes TARIC offered and citations to passages that were shown.

   The first code fills the line with status *check* and source "suggestion"; the inspector shows all three with reasoning and sources, and "Use this" switches. Measured on 58 goods lines: the exact 10-digit code in 90% of attempts ([bakeoff-m1.md](docs/decisions/bakeoff-m1.md)).
4. **Measures.** For each code and origin, TARIC's measures on the date give the duty rates and the supplementary unit.

### Customs value (UCC Art. 70 and 71)

Rules: [valuation.yaml](backend/src/docuai/draft/valuation.yaml), code: [value.py](backend/src/docuai/draft/value.py).

1. **Item price.** The row amount from the invoice. Invoice-level deductions (discount, rebate, credit note printed between the rows and the total) are spread over that invoice's lines in proportion to their amounts, rounded to the cent (the last line takes the remainder).
2. **Currency.** Converted to euro (Bulgaria's national currency from 2026) at the customs rate: the ECB reference rate published on the penultimate Wednesday of the previous month (Implementing Regulation 2015/2447, Art. 146; the latest earlier rate when that day was a holiday). Without a rate, no value is computed and VAL-03 says which currency is missing.
3. **Additions by Incoterm.** When the Incoterm's price leaves out transport (EXW, FCA, FAS, FOB) or insurance (also CFR, CPT), the amounts on freight invoices are added, spread over the lines by gross mass (by value when a line has no mass), under addition code AK (*verify*). INC-01 flags an Incoterm that needs an addition when no amount is in the packet.
4. **Statistical value** equals the customs value for now (*verify*).
5. **Known limits:** every service invoice is treated as freight today, so post-entry costs (storage, inspection, handling after arrival) are wrongly added, and freight for the whole route is added in full, not only up to the EU border. The insured value on an insurance certificate is not a premium, so no insurance is added. A change that separates customs-value costs from VAT-base costs is in progress.

### Duty estimate

Informational only: MISV computes the real duty and the XML carries none ([duty.py](backend/src/docuai/draft/duty.py)). Per line: the preferential measure when its proof of origin is in the packet (see Origin), otherwise the third-country duty. When several rates apply, the lowest ad valorem rate is used, times the customs value. A specific or compound duty is shown as TARIC writes it, without an amount.

### Supplementary units

When TARIC requires a supplementary unit for the code (measure 109, read from the UK Trade Tariff's Northern Ireland service, which applies the EU tariff), the value comes from the line quantity in a matching unit or from the net mass ([supplementary.yaml](backend/src/docuai/draft/supplementary.yaml)): pieces for NAR, litres for LTR, net kg for KGM, net tonnes for TNE. It is never copied from a quantity in another unit; when it can't be derived, SUP-01 asks for it.

### Declaration items

Lines with the same commodity code and origin become one declaration item; masses, packages, prices and values are summed ([grouping.py](backend/src/docuai/draft/grouping.py)). A line without a code or origin stays its own item. Grouping can be switched off per packet. Values no document states come from the declaration template `H1 / IM / A / 40 / 00 / 000` ([template.yaml](backend/src/docuai/draft/template.yaml)).
