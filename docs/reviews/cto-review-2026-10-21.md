# DocuAI: technical review (2026-10-21)

Read-only review of the whole application: extraction, projection, checks, HS/TARIC and origin reasoning, valuation, orchestration, export and the workspace UI. No live provider calls were made. Everything below was verified by reading the code, running the offline gates, replaying the corpus and running small probes against the pure functions.

**Verdict in one paragraph.** The architecture is right and it is really enforced: immutable facts with citations, append-only commands, a pure projection, rules as data, one pipeline path. Gates are green, 662 backend and 136 frontend tests pass, the development corpus replays at 0.917 field accuracy and the synthetic set at 0.996. The biggest risks are not in the design but in a handful of gaps where the system can be **confidently wrong without telling the user**, and in failure paths where it is **silent instead of failing visibly**. Those are listed first, in the order I would fix them. Fixing the top eight items would make the system safe to put in front of a broker; most are small.

## What was measured

| Check | Result |
|---|---|
| ruff, mypy strict, import-linter (14 contracts), file size, no-regex, corpus schema | all green |
| backend unit tests (without Postgres) | 662 passed |
| frontend vitest | 136 passed (18 files) |
| corpus replay, 7 development packets | field accuracy 0.917, document type 0.859, finding recall 1.0, precision 0.895, HS exact 10/11, XML valid 6/7 |
| synthetic corpus, 20 packets | field accuracy 0.996, findings 1.0 / 1.0, XML valid 19/20 |
| junk inputs (empty file, garbage PDF, blank PDF, 1-pixel PNG, .docx, 300-char filename), alone and together | every one handled: unreadable file plus BLK-03, no exception |

Not run: Postgres tests, Playwright, live holdout run (needs provider calls).

## Part 1. Where the system can be confidently wrong (fix first)

These are the cases where a value reaches the draft as "auto" (green, trusted) or an estimate is shown without a warning, although the system had no right to be sure. For a broker tool these matter more than any crash.

### 1. Citation verification accepts partial substrings
`extract/citations.py:find_span` checks only that the value text appears somewhere in the cited line, with no word boundaries. Verified by probe: `2244` is "verified" against `Total gross weight 22440 KG`, `17` against `Invoice No 2024-0017`, `250.00` against `Amount 1250.00`, `39041000` against `HS 3904100080`. A model that returns a truncated number, or a number taken from inside another number, gets confidence 0.95 and status auto. Short numeric fields (package count, quantity, VAT rate, 2-letter origin) are most exposed.
**Fix:** for values that are purely numeric or three characters or shorter, require the match to start and end at a token boundary (whitespace or punctuation); compare against the line's word tokens when they exist. Keep the loose match for descriptions. Add a test with `18` in `18.240,00` expecting unverified.

### 2. One decimal separator per document misreads mixed-format invoices
The invoice extractor picks one separator for the whole document and every number is parsed with it. Turkish and Balkan invoices routinely print amounts US-style (`18,240.00`) and weights EU-style (`22.000 KG`). With separator `.` the net mass becomes 22 kg, at confidence 0.95 and status auto. Nothing flags it unless another document disagrees.
**Fix:** decide the separator per value family (amounts vs masses and quantities), or treat a single-group token such as `22.000` as ambiguous when the document uses both conventions. Lower the confidence of any number that parses only because of the document-level separator.

### 3. A mass with an unreadable unit is read as kilograms
When the unit is unknown or its citation fails, `extract/builder.py:_normalize` returns no normalised value, and `draft/slots.py` falls back to the raw number under the kg field. `1.226 т` (Cyrillic tonne) or `22,5 tn` becomes 1.226 kg or 22.5 kg, shown as "check" but wrong by a factor of 1000 with nothing explaining why. Probe of the unit lexicon: `to`, `tn`, `MTS`, `кг`, `т`, `ADET`, `KOLİ`, `KAP`, `Stück`, `JUMBO BAG`, `rolls` are all unknown.
**Fix:** never emit a `*_mass_kg` observation whose unit could not be read; report a problem instead. Add the Turkish, German and Bulgarian unit tokens to the lexicon (data only).

### 4. Duplicate documents double the declaration silently
`draft/lines.py` makes every row of every usable commercial invoice a goods line, and `matching.py` sums packing-list rows per document type. An e-invoice classified as a commercial invoice (the segmenter got 2 of 10 document types wrong on the corpus), or the same packing list scanned twice, doubles lines, masses, packages and amounts consistently, so MASS-01 and MASS-03 stay quiet and the grouped item is twice the real shipment.
**Fix:** before building slots, deduplicate usable documents of one type by document number and date, or by identical header totals; raise a decision finding when two documents of a type share a number. Never sum rows from two documents whose header totals are identical.

### 5. Row matching sends all packing-list rows to line 1 when descriptions tie
`matching.py` accepts a match at trigram similarity 0.2 and resolves ties to the first invoice line. Verified by probe: three invoice lines "PVC granules S-70 grade A/B/C" with a packing list that prints "PVC GRANULES S-70 big bags" three times (net masses slightly different, as they often are): all three rows land on line 1, whose net mass becomes 30 500 kg. Lines 2 and 3 get LINE-01, but line 1's inflated mass is only visible as a decision because the invoice disagrees. If the invoice prints no masses it is auto.
**Fix:** require a margin between the best and second-best score, raise the floor to about 0.35, leave ties unmatched (LINE-01 already covers that), and mark a sum built from more rows than expected as "check". Put total-like descriptions ("ON 17 PALLETS", "TOTAL") in a YAML stop list.

### 6. Any "origin statement" text turns the invoice into a proof of preferential origin
`draft/supporting.py` makes the invoice an origin declaration (N864) whenever the model fills `origin_statement` with anything non-blank. That proof then (a) selects the preferential duty rate (measure 142) in the estimate, (b) silences ORG-02 for every line in the packet, and (c) satisfies TARIC's document condition. There is no check that the wording is an actual invoice declaration (REX or approved-exporter number), nor that the stated origin matches the line's origin. A model copying "Country of origin: China" into that field claims a preference.
**Fix:** ORG-02 and the duty rule must require a proof whose document origin equals the line's origin. Keep the statement as evidence only when its wording matches a data list of invoice-declaration phrasings; otherwise status check and an info finding. Use `document.invoice_ref` (already extracted, never read) to scope a proof to its invoice.

### 7. The duty estimate ignores anti-dumping and additional-code measures
`draft/duty.py:_choose` drops every measure with an additional code and only considers measure types 103, 106 and 142. Anti-dumping and countervailing duties (552, 553, 554), additional duties and safeguards are never shown, so the "indicative duty" can be far below the real amount with no warning. For plastics, chemicals and steel from Turkey, China and India this is common.
**Fix:** when any measure was dropped, show an info finding on the line ("TARIC lists further measures for this code and origin: anti-dumping 552 …") and list them in the inspector. Do not compute them yet, but never hide them.

### 8. Multi-invoice packets: false VAL-01 and mixed-currency sums
VAL-01 sums all lines against one header total; valuation converts every line with the one header currency; grouping sums amounts regardless of currency. Two genuine invoices in one packet (common for consolidated shipments) always produce a false VAL-01 and, with USD plus EUR, wrong customs values with only a header decision.
**Fix:** VAL-01 per source invoice; each line converted with its own document's currency; refuse valuation on a currency conflict (VAL-02 already fires).

## Part 2. Where it fails silently instead of telling the user

Principle 4 says a blocker is rare and everything else is a finding. Today several failures are neither.

### 9. A failed job leaves the packet "processing" forever
`jobs/worker.py` records the failure on the job after three attempts, but `packets.status` is written only at the end of a successful `process_packet`. The inbox shows "Processing" and the workspace shows the reading banner and skeleton rows indefinitely. Nothing in the UI can see `jobs.last_error`.
**Fix:** a `failed` packet status set in the worker's failure path, a banner with bg and en keys, and `last_error` on the admin debug page.

### 10. One unexpected exception in one file kills the whole packet
`jobs/pipeline.py:_run_file` catches only four exception types. A `KeyError` or `ValidationError` in the builder, a JSON decode error from the OCR response, or a PDFium error not wrapped by `read_pages` propagates through `asyncio.gather` and fails the job (then item 9). The architecture promises per-document isolation; the code delivers it only for typed errors.
**Fix:** a catch-all at the file and document boundary that records the exception as a problem and logs it, keeping the typed catches.

### 11. Extraction problems are never stored or shown
`run.problems` (dropped citations, OCR failures, "provider returned 429", segmentation repairs, truncated answers) only flip the packet to "needs attention". They are not persisted and not shown. A packet whose only invoice failed OCR shows "Nothing needs your attention", "No goods lines yet", and the file is marked "read". A document whose extraction failed is saved with status `ready`.
**Fix:** persist problems per file and document (`documents.status = "failed"`), and project them into a finding (for example `DOC-04 "Could not read <file>: provider error"`, severity decision), parallel to `unreadable_files`. The `document.state.failed` i18n key already exists and is never produced.

### 12. A bad or truncated model answer is cached before it is validated
`llm/client.py` stores the raw completion through the recorder, then validates it. In the app the recorder is the stage cache, so a schema-invalid answer is replayed on every reprocess and fails forever. The Mistral adapter does not reject `finish_reason == "length"` (Anthropic and OpenAI adapters do), so a 60-row invoice that overflows the output budget is recorded as success with half a JSON document.
**Fix:** validate before `recorder.put` (or delete the record on failure); raise `ProviderError` on a length finish reason in `llm/mistral.py`.

### 13. OCR failure discards a file's native pages too
A provider error from `apply_ocr` returns an empty file run, even if five of six pages had a perfect text layer. Also, a page the OCR returns nothing for keeps `needs_ocr=True` with no lines and nothing downstream reports it.
**Fix:** catch the provider error around OCR, continue with the native pages, and report "page N not read" as a problem (item 11).

### 14. Missing commodity codes are not in the attention queue
There is no rule for "line has no commodity code". On the screenshot of a synthetic packet all five lines show an amber "missing" TARIC chip while the queue lists three checks. For a broker the code is the most important gap on the declaration. The same applies to a line where TARIC was not consulted (service down): shown as auto, no finding.
**Fix:** an HS-00 decision finding per line without a declarable code, with "Use suggested code" as the first action when a suggestion exists; an info finding "TARIC not consulted" when the lookup failed.

### 15. Unverified citations get no finding
A value whose cited line does not contain it is kept at confidence 0.50 and status check, but no finding is raised, contrary to ARCHITECTURE §10. The user must scan every chip for the check dot.
**Fix:** a `CIT-01` check finding per unverified observation that won its field, with the cited line text in the message.

### 16. Frontend error states
`WorkspacePage` renders a blank page when the packet or meta query errors (401 after session expiry, 500). `useCommand` has no error handler, so a failed save leaves the old value with no message. An SSE refetch that started before a command can briefly overwrite the just-saved value.
**Fix:** error banner for query errors, a banner on command failure, invalidate instead of `setQueryData` after a command.

## Part 3. Robustness for documents we have not seen

- **Scanner-embedded text layers are trusted as exact.** A PDF produced by scanner software carries an invisible OCR layer; it passes the 10-word gate and every line gets confidence 0.95 with no polygon-level confidence. Add a coverage check (text area vs image area, invisible render mode) and give such layers OCR-grade confidence.
- **Form PDFs where only the pre-printed boxes are text** pass as native and the filled-in values are never OCR'd. Same fix.
- **Segmentation sees only the first 40 lines per page.** A document with a long letterhead or a bilingual form header is classified from the previous page. Make the preview budget a data setting and include the last lines too.
- **The OCR markdown fallback** (used when Mistral returns a page as one table) has no polygons and no confidence, yet citations on it get 0.95. Give it a fixed lower confidence.
- **Row ids depend on the order the model lists line ids**, not purely on coordinates. A re-extraction that lists `[L5, L4]` instead of `[L4, L5]` orphans the user's edits on that line. Use the minimum line number of the cited lines. Two rows citing the same first line collapse into one.
- **Single-row defaults use the model's row count.** If the model returns 1 of 3 rows, the invoice totals (gross, net, packages) attach to that row as auto.
- **Country and currency lexicon gaps** (probe): `$` → none (by design, but then the currency is simply missing; better: offer USD as a candidate with status decision), `TL`, `RMB` → none; `Hong Kong`, `Republic of Korea`, `Made in Taiwan R.O.C.`, `Macedonia`, `T.C.` → none. All data fixes.
- **Services extractor lets the model infer countries** from place names ("a known city or port"), unlike the transport extractor where code derives the country. Route service places through `country_of_place` first.
- **Precedence compares package counts across kinds** (8 pallets vs 1012 bags becomes a header decision) while PKG-01 correctly treats kinds as separate slots. Field status and rule disagree.
- **Text fields are compared without folding**: "BALL VALVE" on the proforma vs "Ball valve" on the invoice makes description and party names a decision on every packet that has both.
- **`mark_upstream` at 0.6 trigram similarity** on company names will mark "ACME Trading GmbH" as the same party as "ACME GmbH" and drop the CMR with only an info finding.
- **Stored command for a renamed field crashes `project()`** (`parse_target` raises inside the view with no handler). Catch and emit ORPHANED.
- **Tolerance rule ids are free strings**: a typo in `tolerances.yaml` silently gives zero tolerance.

## Part 4. HS, TARIC and origin reasoning

The design is good: the model only names candidate headings and ranks codes that TARIC itself listed as declarable on the date; invented codes are dropped; citations are restricted to passages that were shown; the suggested code is always "check", never "auto". 90% exact on the evaluation set is strong.

Gaps:
- **Only the description is sent to the classifier.** Article number, invoice-printed material or grade, and tier-3 context (certificate of analysis, data sheet) are not used, although ARCHITECTURE §4.1 plans it. For chemicals and polymers the CoA often decides between subheadings.
- **No company memory for HS codes.** The plan (memory → printed code → agent) is only implemented for package kinds. A broker who corrects the same supplier's article twice expects the third packet to remember.
- **HS reasoning shows passage references, not the passages.** "Why this code" cannot be checked without leaving the app. Carry the passage text (or the first 300 characters) into `SuggestedCode`.
- **Declaration date = packet creation date.** Every TARIC, exchange-rate and condition lookup keys on it; there is no command to set it. A packet prepared on the 30th and lodged on the 2nd uses last month's customs rate. Add a `SetDeclarationDate` command and show the date on the Preparation panel as editable.
- **Short descriptions** ("SPARE PARTS") retrieve arbitrary rulings and the support count rewards whatever subheading is common in the corpus. Show a low-confidence note when the top candidates' support is below a threshold.
- **Proof of origin applies to every line in the packet**, regardless of which invoice it covers (see item 6).
- **"EU" as origin** does not group with member-state lines and is passed to TARIC as a country. Decide the rule (open input) and normalise.
- **`AcceptSuggestion` is a no-op** and `row.preference` has no producer, so half of ORG-02 is dead. Implement or remove both.

## Part 5. Orchestration and performance

- **No stage timeout.** `RetryPolicy.total_timeout_s` exists but nothing wraps `_run_file` or `enriched_state` in it; a hung provider blocks the single worker for the length of its own timeout (600 s for Anthropic).
- **No per-provider concurrency limit** except TARIC. Ten files start ten OCR and ten segmentation calls at once; inside a file documents are extracted one after another. Add a semaphore per provider and extract documents in parallel under it; that is the cheapest latency win.
- **Live calls in the request path.** `GET /api/packets/{id}` builds reference clients in live mode; a cache miss (a code the user just typed) makes TARIC calls with a 30 s timeout × 3 attempts inside the GET. `apply_command` views the packet twice. Use a short no-retry policy on the request path, or enqueue a reference job and return with the lookup pending.
- **One LISTEN connection per open tab.** With the default pool (5 + 10) about fifteen open workspaces exhaust it and every request waits 30 s. One shared listener per process with in-process fan-out.
- **Projection per view** runs `project()` three to four times and one DB round trip per cached lookup, twice. Fine for a 5-line packet, slow for 50 lines. Batch the recorder reads.
- **Retention is not implemented** (`delete_after` is set, nothing reads it). Files are content-addressed and shared across packets, so deletion needs reference counting.
- **No upload limits** (size, count, media type at the API boundary). An unknown blob is stored as `application/pdf`.
- **Heartbeat failures are swallowed**, and `complete` does not check the lease, so after a DB hiccup two workers can process one job.
- **SetDocumentType does not re-extract**, there is no add/replace file endpoint, and the "Exported" status is never set. All three are promised in ARCHITECTURE §5.

## Part 6. What the broker sees

The workspace is good: the three-pane layout, two-line chips with provenance, the inspector with per-document candidates and the highlighted source box, the Preparation panel with document reading mode, field counts and model versions, the XML preview with per-row source, and the export dialog that lists each missing value with a link. Keyboard navigation of the queue is well done.

What is missing for "was this run successful?":
1. A run status line: documents found / failed, pages OCR'd / unreadable, values verified / unverified, codes validated / not consulted. Today a failed document simply does not exist.
2. Findings for the silent cases above (missing code, unverified citation, failed document, TARIC not consulted, dropped measures).
3. Finding cards that carry an action for every rule: today MASS-01/03, VAL-02/03, DOC-01/02, ORG-01/02, INC-01, HS-01/02, LINE-01 and SVC-* have only "Keep as is". HS cards should offer "Use suggested code".
4. Queue order by money. `Finding.impact` is never populated, so the queue is ordered by severity then rule id, not by value or duty affected.
5. Minor polish: PTY-01 prints the internal key (`declarant_eori: "" is not a valid …`); the "Duty (estimate)" column is clipped at 1920 px; the cover sheet prints raw rule ids (`derived:sum_of_lines`) as the source.

## Part 7. Export

The writer is careful (no empty values, gaps as a comment, lengths clipped, Decimal formatting). Small items: masses are not quantised to the XSD's six decimals (a converted lb or g value fails validation with an opaque error); `TypeOfPackages` is written from text, not a verified CL017 code, so a typed value fails validation instead of showing a gap; `IMPORTER`, `GOODSMEASURE` and `PACKAGING` parents are emitted even when empty; the proposed LRN does not match the format ARCHITECTURE §11 states (the docs should say it is undecided).

## Part 8. Process and documentation

- The corpus is the right instrument, but **all seven development packets are status "draft"**: the 0.917 is accuracy against unverified expectations. The broker verification in open-inputs is the single most valuable next input.
- The holdout has never been run (needs live calls). Run it once before any UI work is called "done".
- Several documentation claims are ahead of the code: per-document failure findings, re-extraction on type change, add/replace file, live fill events, concurrency limits, derived timeouts, impact sorting, retention. Mark them "planned" in ARCHITECTURE.md so the next reader does not rely on them.
- Dead code to delete: `render_page_png`, `ObservationSource.table_id/cell_id/token_ids`, `ExactCustomsNumber.currency/quantize`, `adjustment.charge` (extracted, never read; a surcharge is silently left out of the customs value and causes a false VAL-01).

## Recommended order of work

1. Visible failure: packet `failed` status, catch-all per file, persisted problems as findings (items 9, 10, 11). Half a day.
2. Citation boundary check and unverified-citation finding (items 1, 15). Half a day.
3. Validate before caching; reject truncated Mistral answers (item 12). An hour.
4. Masses with unreadable units never become kg; unit, country and currency lexicon additions (item 3, Part 3). Half a day, data.
5. Document deduplication and conservative matching (items 4, 5). One to two days, with corpus score before and after.
6. Origin proof tied to the line and the invoice; wording check (item 6). One day, needs a broker's phrasing list.
7. Missing-code finding, dropped-measures info, TARIC-not-consulted info (items 7, 14). Half a day.
8. Per-invoice totals and currencies (item 8). One day.
9. Separator per value family (item 2). One day, corpus-scored.
10. Then the orchestration items: stage timeout, provider semaphore with parallel document extraction, request-path lookup policy, shared LISTEN connection.

Everything in 1 to 9 touches extraction, projection or checks, so each change reports the corpus score before and after, as CLAUDE.md requires.
