# Open inputs: what the project needs from a person

Things code can't settle. Each item says what is blocked until it's done. Keep this list current: add an item when work stops on a human decision, and delete it once it's resolved.

## Done (2026-10-16)

Docker Desktop installed; `MISTRAL_API_KEY` and `OPENAI_API_KEY` in `.env`; consent given to send the development packets to Mistral. With that: the Postgres tests run in the gates, `docker compose up --build` works, login works end to end, the workspace and the source-page viewer were checked on a real processed packet, the Mistral OCR response shape matched the parser, and the 7 development packets are recorded with a baseline (`corpus/baseline.json`, field accuracy 0.648 against draft expectations after the model bake-off, docs/decisions/bakeoff-m1.md).

## Decided 2026-10-16

- **Providers:** documents may be sent to Mistral, OpenAI and Anthropic (Anthropic added 2026-10-19 for the Claude Haiku 5.5 comparison; no EU-only requirement for the prototype). Azure Document Intelligence and Google Document AI are out of scope. LlamaParse is a candidate to try later.
- **PDF library:** no AGPL dependencies; PyMuPDF was replaced by PDFium.
- **Intermittent gate failure:** found and fixed. Storage keys were checked with `Path.resolve()`, which on Windows can fail while a parallel write replaces the same file.

## Decided 2026-10-18

- **WCO explanatory notes:** demo and evaluation only. The copy was given to us without a licence, so it is included right away for the demo, with its citations labelled WCO. The HS suggester is measured on the corpus with and without it; if it helps clearly, you buy a licence before any customer uses it, otherwise it is deleted.
- **Admin account:** none needed for now. The local test account `dev-admin` is the one to use (password in `data/dev-admin-password.txt`).
- **Broker checks and MISV details wait for the last step**, once the UI flow is good and a declaration is easy to produce (see "Final step" below).
- **Supplementary units** come from the UK Trade Tariff's Northern Ireland (XI) service, which applies the EU tariff (free, Open Government Licence, attribution in ARCHITECTURE.md §17.2), until EU bulk data is available. Which line quantity they're read from is rule data (`draft/supplementary.yaml`), to verify in the final step.
- **Trying the app costs nothing:** `uv run poe seed-cache` loads the corpus recordings into the app's cache, so dropping corpus files in the app makes no Mistral calls.

## Decided 2026-10-19

- **HS suggester in the pipeline**, provisionally on Claude Haiku 5.5 (`DOCUAI_HS_MODEL`): commodity codes 10/11 on the corpus (8/11 before), with or without the WCO notes (docs/decisions/bakeoff-m1.md). The WCO question is not settled by 3 lines; re-measure on the holdout and the synthetic packets.

## Waiting for you

| What | Why |
|---|---|
| **Designer's review** of the screens (`data/screens/DocuAI-screens-2026-10-20.zip`, synthetic packets only). The six quick wins of PR #1 are in; the rest waits for the designer's notes. | Design decisions are yours and the designer's. |
| **If Claude should ever read documents** (e.g. Mistral out of credits): slim the invoice schema first, by removing a field or reading the origin statement in a separate call. | It changes what the app reads (extract/schemas/invoice.py). |
| **Switch OCR to Claude Haiku 5.5 page reading?** On 76 hand-checked CMRs it lifts DocuAI from 65 % to 83 % (handwriting 28 % → 71 %); docs/decisions/cmr-eval-2026-10.md. Before switching, repeat the development corpus with Haiku OCR and the decided Mistral segment/extract models (`uv run poe corpus --live --ocr anthropic:claude-haiku-5-5 --tag ocr-haiku55-mistral`, about $0.5 of Mistral). | A provider decision, and it costs a live run. |

## Final step: before release (decided 2026-10-18 to do last)

Done once the UI flow is good and a declaration is easy to produce. Most of these need a broker or the company's customs registration.

| What | Where |
|---|---|
| **Company export profile:** the identifiers the Bulgarian customs system (MISV) needs on a real submission: sender and recipient codes, the customs office where the declaration is lodged, the declarant's EORI. Until then the XML is a test draft and lists them as missing. | export dialog, company settings |
| **LRN numbering:** the declarant's own reference for each declaration (up to 22 characters, unique). Until a format is chosen, the export proposes one per packet (date, "DAI", packet id, e.g. `261018DAI3F2A9C41B7`), editable in the dialog. | export dialog |
| **INVOICELINE/InvDest:** what the flag means; until then the optional INVOICELINE element (item price) is not written. | BG415A XSD, `INVOICELINE` |
| **Document codes** marked "verify": rail consignment note N720, certificate of origin N861 or N864, an origin statement printed on the invoice as N864 referenced by the invoice number. | `backend/src/docuai/export/codes.yaml` |
| **Valuation rules:** the addition code AK for freight to the EU border; freight spread by gross mass; the statistical value equal to the customs value; the customs rate from the ECB on the penultimate Wednesday of the month before. | `draft/valuation.yaml`, `reference/rates.py` |
| **Service invoices: where each kind of cost goes** (docs/decisions/service-invoices.md). Costs after entry (port and terminal charges at arrival, storage, inspection, documentation, transport inside the EU, customs agency fees) go only into the VAT base; costs up to the EU border into the customs value; duties paid on the buyer's behalf and "other" into neither. To confirm: handling at the port of entry is after entry; customs agency fees belong in the VAT base; a service already charged with Bulgarian VAT stays out of the VAT base (this is what the filed tr-soap-noodles-sea declaration did); and why the mx-expandable-polystyrene declaration left its 0 % VAT port charges out of the VAT base. | `draft/services.yaml` |
| **Freight across the EU border:** a road freight invoice for Turkey to Haskovo, Devnya or Varna covers the whole route, and only the part up to the border belongs in the customs value. The draft adds the whole amount (as the filed declarations did) and raises SVC-01. Should the split by distance (Art. 138 of Regulation 2015/2447) be offered, and from which distances? | `draft/services.py`, SVC-01 |
| **VAT base on the declaration:** the filed declarations put post-entry costs under 4/9 code BC so that MISV adds them to the VAT base. The draft shows the VAT base but doesn't write BC yet. Should the export write it, per item, and spread how? | `export/bg415a`, `draft/vat.py` |
| **Insurance premium:** insurance certificates give the insured value, not the premium, so a certificate adds nothing. A premium printed on a service invoice is added when the Incoterm leaves insurance out. | `draft/services.yaml` |
| **TARIC conditions (DOC-02):** which fallback actions make a condition a requirement (04, 06, 08, 09), Y-codes treated as the declarant's statement, and the document code → packet document mapping (N851 phytosanitary, N954 EUR.1, N955 EUR-MED, N864 origin declaration). CHED codes (C085 …) and the organic certificate C644 have no packet type yet, so they are always named as required. | `draft/document_codes.yaml` |
| **Preference codes (ORG-02)** that need a proof of preferential origin: 2xx and 3xx; 1xx (none) and 4xx (customs union, A.TR) don't. | `checks/tolerances.yaml` |
| **Invoice declaration wording (ORG-03):** the phrasings that make an origin text printed on an invoice a statement on origin (proof of preferential origin, N864). A first draft lists the EU texts' opening words, REX / approved-exporter references and the titles, in EN, DE, FR, ES, IT, TR and BG. Confirm them, and add the wordings your suppliers actually print. Also confirm that a proof naming an invoice not in the packet should count for every line. | `draft/origin_proofs.yaml` |
| **Units and currencies read from context (2026-10-28):** `MTS` on a weight is metric tonnes; on a length it would be metres; on a plain quantity it stays unread (so no net mass is taken from "23 MTS" of goods). `MT` is tonnes everywhere. A bare `$` is read from its own document: the one dollar ISO code the document prints (USD, CAD, AUD, MXN …), else the currency of the seller's or issuer's country if it uses `$` (a Mexican seller's `$` is MXN), else USD; the last two are marked *check*. A count printed with a word ("935 PACKAGES") is the number. Unchanged: Turkish `KOLİ` → CT (carton; PK is the alternative); `R.O.C.` → Taiwan. Confirm, or say which reading your documents need. | `core/units.py`, `core/currencies.py`, `draft/currency_signs.py`, `core/countries.py` |
| **Duty estimate rules:** third-country duty 103, or a preference only with its proof in the packet (106 with an A.TR; 142 with an EUR.1, EUR-MED or origin declaration). The measure types named but not computed (DUTY-01: 551–555 anti-dumping and countervailing, 651/652/695 additional duties, 696 safeguard) and their names: complete the list, and say whether any of them should be computed. | `draft/duty.yaml` |
| **The 10 corpus `expected.json` files**, verified and set to `"status": "verified"`. Until then the corpus score measures against drafts. Recurring doubts: package kind (filed PC vs documents' JB/PX), origin (filed EU vs BE/DE), the SET_4 second CMR, SET_3 `DOC-01` (are transit declarations transport documents?), SET_7 being an H2 warehousing declaration, and whether a credit note's amount belongs in the invoice total (SET_6). | each packet's `notes.md` |
| **HS evaluation case `urea-fertilizer`:** changed on 2026-10-20 from 3102 10 12 (its own line reads "in aqueous solution, 31,8-33,2 % urea") to 3102 10 19 for granular 46 % N urea. Confirm. | `corpus/hs_eval/cases.yaml` |
| **Bulgarian UI glossary** (DESIGN.md §8) and the bg catalogue wording | `frontend/src/i18n/bg.json` |
| **EUCDM DE numbers** marked "verify": delivery-terms sub-elements, item price, exporter | `backend/src/docuai/draft/field_keys.py` |
| **SET_1 `files/11-atr.pdf`** (7 MB) was classified without being read: confirm it is the 10 German A.TRs | `corpus/packets/de-hdpe-granules-road-2024/notes.md` |

## Known gaps (code, no input needed)

| What | Where |
|---|---|
| **Changing a document's type doesn't re-read it.** The holdout run (2026-10-27, field accuracy 0.780) lost every goods line of tr-soap-noodles-road-2020 because its commercial invoice was segmented as "other"; a user who corrects the type still gets no lines. Re-extract on `SetDocumentType` (ARCHITECTURE §5 promises it). | `jobs/`, `api/` |
| **Implausible CMR numbers pass silently:** the CMR evaluation shows package counts such as 1 920 001 and a "gross mass" that is an HS code (89429090). A plausibility check (packages ≤ gross mass in kg, a mass that looks like a commodity code) would turn these into findings. | `checks/` |
| **Further measures in the inspector:** DUTY-01 names anti-dumping and other measures the estimate leaves out, but the inspector doesn't list `draft.further_measures` yet (needs a component, a `/design` entry and a DESIGN.md section). | `frontend/src/workspace` |
| **Three new cross-document checks**, proposed 2026-10-20 and not built: parties (invoice seller vs the CMR/B/L sender and certificates, buyer vs consignee), invoice references (a certificate or CMR naming another invoice number), and a "commercial invoice" whose lines look like services or match no packing list / CMR goods. | `checks/` |
| **TARIC on the declaration date in mock mode:** the app asks TARIC for the packet's creation date, so replaying the corpus in the app has no duty, supplementary units or HS suggestions (the recordings are for the filed dates). Real use is unaffected. | `jobs/packets.py` |
| **Package kinds the app accepts:** a user can only set the kinds the unit tables know (PX, BG, JB, CT, BX, CS, DR, PK, RO), so a super sack can't be declared as its own Rec. 21 code (e.g. 43). Supplier terms such as "SS6" are remembered per company once a user picks one of these (2026-10-20). | `core/units.py` |
| **The commercial invoice (N380) is never written to the BG415A document list**: the export lists supporting documents with a number, and invoices weren't one (spotted 2026-10-20; the invoice now reports its number, but is still kept off the list). | `export/declaration.py`, `draft/supporting.py` |

## Housekeeping

| # | What |
|---|---|
| 1 | **Anonymise the packets** before `files/`, `reference/` or `recordings/` leave this machine (they are git-ignored until then). |
