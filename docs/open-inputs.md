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
| **Try the app** (steps in the conversation of 2026-10-18): sign in, drop the files of one corpus packet, watch it fill, open a line's value, open the export and the debug view (`/debug/packets/<id>`). | Claude can't sign in: reading the local test password is blocked. |
| **Re-record the invoice reading** (branch `invoice-origin-statements`: `uv run poe corpus --live`, then `--synthetic --live`) | `extract_invoice.v3` also reads an origin statement, so every invoice is read again: Mistral Large, a few dollars. Until then that branch can't pass the corpus check and isn't merged. |
| **Holdout run** (`uv run poe corpus --holdout --live`) | The M1/M2 exit check on the 3 holdout packets needs live calls (33 files); not run to save costs until you say so. |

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
| **Duty estimate rules:** third-country duty 103, or a preference only with its proof in the packet (106 with an A.TR; 142 with an EUR.1, EUR-MED or origin declaration). | `draft/duty.yaml` |
| **The 10 corpus `expected.json` files**, verified and set to `"status": "verified"`. Until then the corpus score measures against drafts. Recurring doubts: package kind (filed PC vs documents' JB/PX), origin (filed EU vs BE/DE), the SET_4 second CMR, SET_3 `DOC-01` (are transit declarations transport documents?), SET_7 being an H2 warehousing declaration, and whether a credit note's amount belongs in the invoice total (SET_6). | each packet's `notes.md` |
| **Bulgarian UI glossary** (DESIGN.md §8) and the bg catalogue wording | `frontend/src/i18n/bg.json` |
| **EUCDM DE numbers** marked "verify": delivery-terms sub-elements, item price, exporter | `backend/src/docuai/draft/field_keys.py` |
| **SET_1 `files/11-atr.pdf`** (7 MB) was classified without being read: confirm it is the 10 German A.TRs | `corpus/packets/de-hdpe-granules-road-2024/notes.md` |

## Known gaps (code, no input needed)

| What | Where |
|---|---|
| **A printed 6-digit code that isn't extracted** (`de-hdpe-granules-road-2024` prints 390120): the line goes to the HS suggester, which reads "HDPE PIPE … CRP100" as plastic pipe (3917). Extracting the printed code fixes it; a stronger HS model may too. | extraction, `hs/suggest.py` |
| **Package kind as a supplier's own code** (the Mexico packet prints "SS6" for a super sack): no global mapping, by design; the user picks it in the app, and company memory (M4) will remember it. | `core/units.py`, company memory |
| **Origin statements printed on invoices: built, not yet recorded** (branch `invoice-origin-statements`, 2026-10-20). The invoice reading (`extract_invoice.v3`) reports the statement; it then counts as an origin declaration (N864, invoice number and date). Needs the live re-recording of every invoice reading before it can be merged. | `extract/invoice.py`, `draft/supporting.py` |
| **The commercial invoice (N380) is never written to the BG415A document list**: the export lists supporting documents with a number, and invoices weren't one (spotted 2026-10-20; the invoice now reports its number on the `invoice-origin-statements` branch, but is still kept off the list). | `export/declaration.py`, `draft/supporting.py` |
| **TARIC bulk nomenclature (optional):** would allow offline code completion; the public web service is asked code by code instead. | `reference/completion.py` |

## Housekeeping

| # | What |
|---|---|
| 1 | **Anonymise the packets** before `files/`, `reference/` or `recordings/` leave this machine (they are git-ignored until then). |
