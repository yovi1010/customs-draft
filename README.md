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

## Running the app

You need Docker Desktop running, and a `.env` file in the repository root with the provider keys (`MISTRAL_API_KEY`, `ANTHROPIC_API_KEY`; see `.env.example`). Leave the model settings out of `.env`: the defaults are the decided models (Mistral Medium splits and names the documents, Mistral Large reads them, Claude Haiku 5.5 reads service invoices and suggests HS codes).

1. Start everything (database, API, worker, web) from the repository root:

   ```bash
   docker compose up --build -d
   ```

   The first build takes a few minutes. Database migrations run on their own.
2. Open http://localhost:8080 and sign in. The local test account is `dev-admin`; its password is in `data/dev-admin-password.txt`. A new company and admin are made with `uv run python -m docuai.accounts.cli create-company --name "…" --admin <username>`.
3. Drop a packet's files (PDF, JPG, PNG) on the Inbox. The draft fills in as documents are read (about a minute); open a value to see where it came from, then open the export.
4. Stop with `docker compose down` (your data stays).

Every document is read with live provider calls, which cost money (roughly a few cents per document). `uv run poe seed-cache` loads the corpus recordings, so dropping the corpus packets then costs nothing. To watch what happened to one packet, open `/debug/packets/<packet id>`. Logs: `docker compose logs -f worker`.

For development without Docker for the app itself: `docker compose up -d db`, then `uv run poe api` and `uv run poe web` in two terminals (http://localhost:5173).

To check the whole path in a browser without provider keys: `uv run poe web-smoke` (needs `docker compose up -d db`; the first time also `cd frontend && npx playwright install chromium`). It signs in, drops a synthetic packet, waits for the draft and downloads the BG415A file, on its own database (`docuai_e2e`, rebuilt each run) with recorded model answers.

Successor to `customs_automation`. That repo stays frozen as a read-only reference until this one passes it on the corpus (milestone M3).

## How DocuAI decides

This section is the reference for how every value in the draft is found or calculated. The numbers and lists live in rule files (YAML), named below; the code only applies them. Anything marked *verify* is waiting for a broker's confirmation ([docs/open-inputs.md](docs/open-inputs.md)).

### The ground rules

- **Models read, code decides.** A language model only reports what is printed on a document, with the line it is printed on. Choosing between documents, arithmetic, unit conversion, currency conversion and every check is plain code, the same answer every time.
- **Every value has a source.** A value comes from a document (with the page and the box it is printed in), from a rule (with the rule's name and its inputs), from a suggestion, from the declaration template, or from the user. The inspector shows which.
- **Nothing blocks the draft except three blockers** (no readable file, no invoice-like document, no goods lines). Everything else is a finding: *decision* (sources disagree or something must be chosen), *check* (please look), or *info*. Findings never stop the export; open ones are listed on the PDF cover sheet. A file or document whose reading failed (a provider error, an unexpected error) is a finding too (DOC-04, DOC-05) and the rest of the packet is still drafted; a job that gives up marks the packet *failed* instead of leaving it processing.
- **User edits always win.** An edit is stored as a command, never mixed into the documents' facts, and re-applied on top of the machine draft every time.
- **Dates.** Every lookup (TARIC, exchange rates, supplementary units) uses the declaration date: the date the packet was created in the app.

### Reading the documents

1. **Text.** A PDF page with a real text layer (at least 10 words, at most 2% unreadable characters) is read directly, with exact positions. Other pages, scans and photos are read by a vision model (Claude Haiku 5.5, `DOCUAI_OCR_MODEL`), one call per page image: it writes out every text line as printed, with a box for where it sits on the page. The boxes are estimates, so on such pages the inspector highlights the value's line roughly. Measured on 76 hand-checked CMRs it reads 82.6 % of the values right, against 65.2 % with Mistral OCR (handwriting 68.6 % against 27.5 %; [ocr-comparison-m1.md](docs/decisions/ocr-comparison-m1.md)).
2. **Splitting and type.** The model describes every page of a file (longer files in windows of 6 pages): the type of the document it belongs to (from the registry, [document_types.yaml](backend/src/docuai/draft/document_types.yaml)), whether it starts with a heading, its printed page number ("2 of 3"), the document's own numbers, the issuer and "continued" cues. Code then decides where documents start, adding up how much each cue counts ([segment_rules.yaml](backend/src/docuai/extract/segment_rules.yaml)): printed page numbers and the same or a different document number count most. A document's type is a vote of its pages. The type decides how much is extracted: tier 1 (invoices, packing lists, transport documents) in full; tier 2 (proofs of origin, A.TR, freight and insurance documents, transit, certificates) key fields only; tier 3 (analyses, data sheets, other) classified and stored, not extracted.
3. **Extraction.** One model call per document, with the prompt for its type ([backend/src/docuai/llm/prompts/](backend/src/docuai/llm/prompts/)). The model copies values exactly as printed and cites their line. Code checks the value is really in that line (a number only whole, never inside a longer number); if not, the value is kept with low confidence, marked *check*, and CIT-01 asks for a look at the page.
4. **Normalisation (code).** Numbers are parsed with the decimal separator the document's own numbers settle, separately for amounts and for quantities and masses (an invoice may print `18,240.00 USD` and `22.000,50 KG`). A number that reads two ways (`22.000`: 22 or 22 000) when nothing of its kind settles which is read with the document's separator, marked *check*, and NUM-01 asks for a look at the page. Units are mapped to UN/ECE codes (kg, t, m, pallets, bags…), currencies to ISO 4217, country names in any language to ISO 3166 codes (CLDR data). A name or unit that isn't known stays as printed and is not guessed. Some are read from their context, by rules kept as data:
   - **A unit that means two things** is read by the kind of field it is on ([core/units.py](backend/src/docuai/core/units.py)): `MTS` on a gross or net mass is metric tonnes, on a length metres. On a plain quantity it stays unread, so no net mass is taken from it; a mass whose unit is still unknown raises MASS-04.
   - **A count printed with a word** ("935 PACKAGES", "40 big bags") is the number. A count with a weight or measure ("935 KGS") is not a count.
   - **A currency sign several currencies use** (`$`) is read from its own document ([draft/currency_signs.py](backend/src/docuai/draft/currency_signs.py)): the one dollar currency the document prints as a code elsewhere (a "Currency: CAD" field, a total in USD); else the currency of the seller's or issuer's country, if it uses `$` (a Mexican seller's `$` is MXN); else USD, the trade convention. The last two are guesses, so the value is marked *check*. A sign that names one currency (`US$`, `€`) is read directly and never reinterpreted.
5. **Second reading of scanned pages** ([extract/second_look.py](backend/src/docuai/extract/second_look.py)). A misread that looks plausible (1 355 kg for 1 655 kg, the carrier's name taken for the consignee's) passes every other check. So for a document read from page images, its key values ([second_look.yaml](backend/src/docuai/extract/second_look.yaml): on a CMR the gross mass, the package count and kind, the sender and the consignee; on an invoice the total, currency, Incoterm, gross mass, packages, seller, buyer and number; on a packing list its totals) are read once more by the page reader, from the page images and a zoomed view around each value's line. The model is not shown the first reading, so it can't just agree with it, and it compares nothing. Code compares the two readings with the same normalisation as everything else: spacing, separators, case, accents and punctuation don't count, and a name that holds the other ("BRT Spa" in "BRT Spa Fil 166") is the same name. When they really differ, the value is marked *check* and READ-01 shows both readings, with "Use the second reading" as one click. Never blocking. On 76 hand-checked CMRs it cut the wrong values that nothing flagged from 37 to 26 of 293, and flagged 5 values that were right ([cmr-eval-2026-10.md](docs/decisions/cmr-eval-2026-10.md)).

### Choosing between documents (precedence)

When several documents give the same field, one table decides ([precedence.yaml](backend/src/docuai/draft/precedence.yaml)):

| Fields | Order (first wins) |
|---|---|
| Gross and net mass, package count and kind | packing list → CMR → bill of lading / waybills → invoice |
| Value, currency, Incoterm, parties, row amounts, quantities, descriptions | commercial invoice → proforma |
| Origin | EUR.1 → EUR-MED → origin declaration → certificate of origin → invoice (only these types) |
| Country of dispatch | CMR → B/L → waybills → invoice |
| Commodity code | invoice → proforma → transit declaration → export declaration → packing list → certificates → transport documents; *fill only*: a lower-ranked document's code fills a row whose invoice prints none, but never contests a printed one |

If lower-ranked documents disagree with the chosen value, the field is marked *decision* and every source's value is shown, so the user can pick another with one click. A chosen value read with less than 0.80 confidence is marked *check*.

**Documents of an earlier purchase or leg are not used** ([draft/upstream.py](backend/src/docuai/draft/upstream.py)), and DOC-03 says so. *An earlier purchase*: a document whose buyer or consignee sells the goods on another invoice of the packet (the manufacturer's invoice to the exporter). *An earlier leg*: when a transport document brings the goods to the buyer from outside the EU (the list is data, [upstream.yaml](backend/src/docuai/draft/upstream.yaml)), another transport document dispatched from a different country and not to the buyer is the leg before the goods were re-loaded (the sea leg Antwerp to Istanbul before the truck to Sofia); its masses and package counts are not compared (PKG-01, MASS-01). A sea leg that itself brings the goods into the EU is used. Setting the document's type overrides both.

**Company memory: package kinds** ([draft/memory.py](backend/src/docuai/draft/memory.py)). A package kind the unit tables don't know, such as a supplier's own code ("SS6" for a super sack), gives no value and raises PKG-02. When a user then sets the kind, the company remembers each unknown term the packet's documents print (compared folded: case and spacing, never fuzzily). On later packets of the same company, a document printing that term gets the remembered code as an ordinary candidate, so precedence and disagreements work as usual; the value is always marked *check* and the inspector says it was remembered. Memory is per company, append-only (the last choice for a term wins) and outlives the 4-day packet retention.

### Goods lines and masses

- **Goods lines** come from the rows of the invoice (or the proforma when there is no invoice). Rows of other documents (packing lists, later bills of lading) are matched to them by article number, description similarity and equal net mass. Several matched rows (lots, containers) are summed per document type. A row that resembles two lines about equally is left unmatched rather than guessed (three invoice grades and one packing-list wording would otherwise all land on the first line), and so is a total row such as "TOTAL" or "ON 17 PALLETS"; LINE-01 then lists them. A sum of several rows on one line, from a document with no more rows than the invoice has lines, is marked *check*. Thresholds and the stop list: [matching.yaml](backend/src/docuai/draft/matching.yaml).
- **The same document twice** ([draft/duplicates.py](backend/src/docuai/draft/duplicates.py)): a later document of the same type that prints the same number (and no different date), or that prints the same header totals (amount, gross mass, packages) and the same rows, is a duplicate and is not used, so its rows are never counted twice. DOC-06 (decision) says so and offers *Use both*. Two documents of a type that share a number but not a date are both used, with the same finding.
- **Rules for missing row values** (each recorded with its lineage, [extract/builder.py](backend/src/docuai/extract/builder.py)):
  - an invoice with a single goods row: the row takes the invoice's total gross mass, net mass and package count;
  - a quantity in a mass unit (kg, t) is the row's net mass;
  - a mass printed in a unit the lexicon ([core/units.py](backend/src/docuai/core/units.py)) can't read is never taken as kilograms: the field stays empty (or takes another document's value) and MASS-04 shows what was printed;
  - a quantity in a packaging unit (bags, pallets) is the row's package count;
  - an origin stated once for all goods applies to every row.
- **Shipment totals** ([derived.py](backend/src/docuai/draft/derived.py)): when the documents for the gross mass are partial (one packing list per container), the header totals are their sum. A header total no document gives is the sum of the lines.
- **Checks:** net mass above gross mass (MASS-02), gross mass differing between documents by more than 2% (MASS-01), lines not adding up to the header gross mass (MASS-03, Bulgarian rule RBG022), package counts differing (PKG-01), and numbers that are wrong on their face (MASS-05, PKG-03: a mass a truck can't carry, more packages than kilograms, a count equal to the mass, a number shaped like a commodity code; checks, never blocking). Tolerances: [tolerances.yaml](backend/src/docuai/checks/tolerances.yaml).

### Origin

- **Where origin comes from.** Only proofs of origin and the invoice may give a line's origin, in this order: EUR.1, EUR-MED, origin declaration (statement on origin), certificate of origin, then the invoice. A proof of origin that names one country for the whole document gives that origin to every line.
- **An A.TR is never a proof of origin.** It proves that the goods are in free circulation in the EU–Turkey customs union, which gives a duty exemption, but it says nothing about where the goods were made.
- **Disagreement.** When the proof of origin and the invoice give different countries, the proof wins, the line is marked *decision* and ORG-01 explains it.
- **Preference** (duty estimate only, [duty.yaml](backend/src/docuai/draft/duty.yaml)): the EU–Turkey preference (TARIC measure type 106) applies only with an A.TR in the packet (for the line's invoice when it names one); a tariff preference (142) only with an EUR.1, EUR-MED or origin declaration. Otherwise the third-country duty (103) is used.
- **A proof of origin is for certain lines only** ([origin_proofs.py](backend/src/docuai/draft/origin_proofs.py)). An EUR.1, EUR-MED or origin declaration counts for a line only when the origin it states is the line's origin. A document that names an invoice of the packet (its invoice reference, matched to the invoice number ignoring spaces, dashes and case) is for that invoice's lines only; one that names none of the packet's invoices is for every line. The duty estimate, ORG-02 and the TARIC conditions all use this.
- **Origin statement on the invoice** ([supporting.py](backend/src/docuai/draft/supporting.py)). An exporter's statement on preferential origin printed on the invoice (an invoice declaration) counts as an origin declaration (N864) with the invoice's number and date, for that invoice's lines: it proves a tariff preference for the duty estimate, ORG-02 and the TARIC conditions, and goes onto the declaration's document list. The invoice itself is not listed there. Only a text worded as a declaration counts: it must contain one of the phrasings in [origin_proofs.yaml](backend/src/docuai/draft/origin_proofs.yaml) (EN, DE, FR, ES, IT, TR, BG; compared word by word, ignoring case, accents and punctuation). Any other text ("Country of origin: China", "We certify this invoice to be true") is not a proof, and ORG-03 (information) says so.
- **Preference without proof (ORG-02, check).** A line's preference code (EUCDM 14 11) of 2xx or 3xx needs an EUR.1, EUR-MED or origin declaration that is for the line (above); 100 (no preference) and 4xx (customs union, proven by an A.TR) don't. ORG-02 also fires if the duty estimate ever used a tariff preference without its proof.
- *Verify:* whether the filed origin should be the country (DE, BE) or "EU" for EU-origin goods coming back through Turkey; the preference code lists. The preference is not written to the BG415A XML yet.

### HS / TARIC codes

1. **A printed code wins.** The code the invoice prints for the row is used as printed. When the invoice prints none, a code printed for the same goods on a supporting document (a transit declaration's item, a certificate's goods entry) fills it: the document's goods entries are matched to the invoice lines like packing list rows ([matching.py](backend/src/docuai/draft/matching.py)).
2. **TARIC check on the declaration date** (the chapter's TARIC nomenclature on that date, [reference/completion.py](backend/src/docuai/reference/completion.py), [reference/nomenclature.py](backend/src/docuai/reference/nomenclature.py)):
   - a 10-digit code that TARIC knows and that is declarable: *valid*;
   - a 6- or 8-digit code with exactly one declarable 10-digit code under it: *completed* to that code, with lineage;
   - several declarable codes under it: the line is marked *decision* and the candidates are offered (HS-02);
   - a code TARIC doesn't know or that isn't declarable on that date: *decision* (HS-01);
   - a line still without a declarable 10-digit code (none printed, too short, or only a suggestion nobody confirmed): *decision* in the attention queue (HS-00), with "Use suggested code" as the first action when the suggester proposed one;
   - a code TARIC could not be asked about (service down): *info* (HS-03), so the line isn't shown as checked.
3. **Suggestion when no valid code exists** ([hs/suggest.py](backend/src/docuai/hs/suggest.py)). A fixed workflow, not a free agent:
   1. search the customs knowledge (EU section and chapter notes, CN explanatory notes, WCO explanatory notes, BTI rulings) by words and by meaning (multilingual vectors, so English descriptions also find German and French rulings);
   2. the model names up to 3 candidate headings, citing the passages;
   3. code lists the 10-digit codes declarable under them on the date, from the chapter's TARIC nomenclature (one download per chapter and date, so every code is found, including endings such as `2203 00 01` or `3904 10 00 15`); a code under a TARIC grouping heading carries that heading in its text ("Soda flux calcinated diatomaceous earth: Other"), so two codes that both read "Other" stay apart; a candidate with no declarable code (an outdated or invented code) is widened 8 → 6 → 4 digits;
   4. the model ranks up to 3 of those codes, citing passages and saying what would make another code apply;
   5. code keeps only codes TARIC offered and citations to passages that were shown.

   The first code fills the line with status *check* and source "suggestion"; the inspector shows all three with reasoning and sources, and "Use this" switches. Measured on 58 goods lines, 3 attempts each: the exact 10-digit code in 156 of 174 attempts (90%), the right 6 digits in 161 ([bakeoff-m1.md](docs/decisions/bakeoff-m1.md)).
   - **A printed code with several completions** (HS-02, e.g. 3904 10 00 with four TARIC codes) skips the search: the model only ranks its completions, the first fills the line for checking, and the inspector shows at most three with their TARIC texts.
4. **Measures.** For each code and origin, TARIC's measures on the date give the duty rates and the supplementary unit.

### Customs value (UCC Art. 70 and 71)

Rules: [valuation.yaml](backend/src/docuai/draft/valuation.yaml), code: [value.py](backend/src/docuai/draft/value.py).

1. **Item price.** The row amount from the invoice. VAL-01 compares the lines with the invoice total; with several invoices that each print a total, each invoice's lines are compared with its own total. Invoice-level deductions (discount, rebate, credit note printed between the rows and the total) are spread over that invoice's lines in proportion to their amounts, rounded to the cent (the last line takes the remainder).
2. **Currency.** Converted to euro (Bulgaria's national currency from 2026) at the customs rate: the ECB reference rate published on the penultimate Wednesday of the previous month (Implementing Regulation 2015/2447, Art. 146; the latest earlier rate when that day was a holiday). Without a rate, no value is computed and VAL-03 says which currency is missing. A packet with several invoices (a USD and a EUR one) converts each line from its own invoice's currency ([currency.py](backend/src/docuai/draft/currency.py)); when a line's currency can't be told (its invoice states two, or it states none and the invoices disagree), no value is computed rather than mixing currencies, and VAL-02 asks.
3. **Additions by Incoterm.** When the Incoterm's price leaves out transport (EXW, FCA, FAS, FOB) or insurance (also CFR, CPT), the service costs that arise *before the goods enter the EU* are added (see the next section), spread over the lines by gross mass for transport and handling, by value for insurance, under addition code AK (*verify*). INC-01 flags an Incoterm that needs an addition when no amount is in the packet.
4. **Statistical value** equals the customs value for now (*verify*).
5. **Known limits:** freight for a route that crosses the EU border (Turkey → Bulgaria by road) is added in full, with a check (SVC-01), because the packet doesn't say how much of the route lies before the border (Implementing Regulation 2015/2447 Art. 138 allows a split by distance). The insured value on an insurance certificate is not a premium, so a certificate adds nothing; a premium printed on a service invoice is added.

### Service invoices and the VAT base

Packets often hold invoices for services around the shipment: freight, port and terminal charges, storage, inspection, trucking to the importer, customs agency fees. Rules: [services.yaml](backend/src/docuai/draft/services.yaml); reasoning and the filed declarations it was checked against: [docs/decisions/service-invoices.md](docs/decisions/service-invoices.md).

1. **Reading (model).** Each service line is read as printed: description, amount, currency, where it starts and ends (or where it was done), and the invoice's VAT rate. The model also names the kind of service from a fixed list (transport, insurance, handling, storage, inspection, documentation, forwarding, customs clearance, duties and taxes, other) and the country of each place.
2. **Before or after entry (code).** Transport is judged by its route: outside the EU → outside is before entry, inside → inside is after entry, outside → inside crosses the border. Handling, storage, inspection, documentation and forwarding are judged by where they are done (a place in a member state is after entry). Customs agency fees always go to the VAT base; duties and taxes paid on the buyer's behalf go nowhere (the duty is counted once, from the estimate).
3. **Where each amount goes:**

   | Service line | Goes to |
   |---|---|
   | before entry, the Incoterm leaves it out of the price | customs value |
   | before entry, already in the price | neither |
   | crosses the border | customs value, whole amount, with check SVC-01 |
   | place unknown | customs value, as before, with check SVC-02 (after entry if Bulgarian VAT is charged) |
   | after entry, 0 % VAT (VAT Act Art. 30) | VAT base only |
   | after entry, Bulgarian VAT charged | neither (a domestic supply, already taxed) |

4. **VAT base (indicative)** = the lines' customs values + the duty estimate + the after-entry service costs (VAT Directive Art. 85–86, Bulgarian VAT Act Art. 55). Every part keeps its source; the Values tile and the inspector show each service line and where it went. MISV computes the real VAT. Checked against the filed soap-noodles declaration: VAT base 33,921.44 = customs value 33,442.26 + port charges 479.18, with the 20 %-VAT trucking left out.
5. *Verify:* every treatment in services.yaml, and whether the BG415A export should write after-entry costs under code BC, as the filed declarations do (it doesn't yet).

### Documents TARIC requires (DOC-02)

For each code, origin and date, the measures' conditions (read from the UK Trade Tariff's Northern Ireland service, which applies the EU tariff; the EU TARIC web service returns none) say which documents the goods need: a phytosanitary certificate (N851), a licence, a proof of origin for a preference. A condition counts as a requirement only when TARIC refuses the goods without one of its options; conditions that only change the duty are skipped. [document_codes.yaml](backend/src/docuai/draft/document_codes.yaml) maps TARIC document codes to the packet's document types. A matching document's code, number and date go onto the declaration item; otherwise DOC-02 lists the options ("one of these"): severity *check* when every option needs a real document, *info* when one option is a statement (Y-codes such as "goods not concerned"). DOC-02 never blocks; the user can keep the draft as it is. *Verify:* which condition actions make a requirement, and the code-to-document mapping.

### Duty estimate

Informational only: MISV computes the real duty and the XML carries none ([duty.py](backend/src/docuai/draft/duty.py)). Per line: the preferential measure when a proof of origin is for the line (see Origin), otherwise the third-country duty. When several rates apply, the lowest ad valorem rate is used, times the customs value. A specific or compound duty is shown as TARIC writes it, without an amount.

**Further duties are named, not computed (DUTY-01, information).** Anti-dumping and countervailing duties (551–555), additional duties (651, 652, 695) and safeguards (696), and any third-country or preferential rate that depends on the producer (a TARIC additional code), are left out of the amount, but never hidden: the line gets DUTY-01 listing each one with its additional codes, and the draft keeps them per line (`further_measures`) for the inspector. The types and their names are data in [duty.yaml](backend/src/docuai/draft/duty.yaml). The real duty can be higher than the estimate.

### Supplementary units

When TARIC requires a supplementary unit for the code (measure 109, read from the UK Trade Tariff's Northern Ireland service, which applies the EU tariff), the value comes from the line quantity in a matching unit or from the net mass ([supplementary.yaml](backend/src/docuai/draft/supplementary.yaml)): pieces for NAR, litres for LTR, net kg for KGM, net tonnes for TNE. It is never copied from a quantity in another unit; when it can't be derived, SUP-01 asks for it.

### Declaration items

Lines with the same commodity code, origin and invoice currency become one declaration item; masses, packages, prices and values are summed ([grouping.py](backend/src/docuai/draft/grouping.py)). Amounts in different currencies are never summed. A line without a code or origin stays its own item. Grouping can be switched off per packet. Values no document states come from the declaration template `H1 / IM / A / 40 / 00 / 000` ([template.yaml](backend/src/docuai/draft/template.yaml)).
