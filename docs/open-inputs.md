# Open inputs: what the project needs from a person

Things code can't settle. Each item says what is blocked until it's done. Keep this list current: add an item when work stops on a human decision, and delete it once it's resolved.

## Done (2026-10-16)

Docker Desktop installed; `MISTRAL_API_KEY` and `OPENAI_API_KEY` in `.env`; consent given to send the development packets to Mistral. With that: the Postgres tests run in the gates, `docker compose up --build` works, login works end to end, the workspace and the source-page viewer were checked on a real processed packet, the Mistral OCR response shape matched the parser, and the 7 development packets are recorded with a baseline (`corpus/baseline.json`, field accuracy 0.648 against draft expectations after the model bake-off, docs/decisions/bakeoff-m1.md).

## Decided 2026-10-16

- **Providers:** documents may be sent to Mistral and OpenAI (no EU-only requirement for the prototype). Azure Document Intelligence and Google Document AI are out of scope. LlamaParse is a candidate to try later.
- **PDF library:** no AGPL dependencies; PyMuPDF was replaced by PDFium.
- **Intermittent gate failure:** found and fixed. Storage keys were checked with `Path.resolve()`, which on Windows can fail while a parallel write replaces the same file.

## Waiting for you (M1/M2 close-out, 2026-10-17)

| What | Why |
|---|---|
| **Holdout run** (`uv run poe corpus --holdout --live`) | The M1/M2 exit check on the 3 holdout packets needs live calls (33 files); not run to save costs until you say so. |
| **Check the debug view and live fill in the app** | Sign in to http://localhost:8080 (the stack is running), drop a packet (e.g. the files of `corpus/synthetic/packets/syn-basic-fca/files/`), watch the workspace fill without reloading, then open `/debug/packets/<id>`. Claude could not sign in: reading the local test password was blocked. |

## Decisions

| # | What | Needed by |
|---|---|---|
| 4 | **WCO explanatory notes licence** (ARCHITECTURE.md §17.2) | before any paying customer |
| 5 | **Your own admin account.** A local test account `dev-admin` exists (password in `data/dev-admin-password.txt`, git-ignored). Create yours with `docker compose exec api python -m docuai.accounts.cli create-company --name "…" --admin <username>`. | when you start using the app |

## For the BG415A export (M3)

| What | Where |
|---|---|
| **Company export profile:** MISV sender and sender code, recipient and recipient code, lodging office (CL141), declarant EORI. Without them the XML export lists them as gaps. | `export/declaration.py` `ExportProfile` (until a company settings screen exists) |
| **Document codes** marked "verify": rail consignment note N720, certificate of origin N861 or N864. | `backend/src/docuai/export/codes.yaml` |
| **INVOICELINE/InvDest:** what the flag means (the item price is not written until it is known). | BG415A XSD, `INVOICELINE` |
| **LRN numbering:** how your LRNs are built (the export asks for one; MISV format `an..22`). | export dialog |
| **TARIC bulk nomenclature (optional):** the CIRCABC download link is gone and its API needs a login. Codes are currently completed by asking the public TARIC web service code by code. Bulk files would allow offline lookups and the full list of codes under a heading. | `reference/completion.py` |
| **Valuation rules to verify:** the addition code AK for freight to the EU border; freight spread by gross mass; the statistical value equal to the customs value; the customs rate taken from the ECB on the penultimate Wednesday of the month before (and the day before it on a holiday). | `draft/valuation.yaml`, `reference/rates.py` |
| **Freight inside the EU:** a freight invoice may cover the whole route, but only the part up to the EU border is added. Today the whole amount is added. How do you split it (border-point amount on the invoice, a share by distance, or entered by hand)? | `draft/value.py` |
| **Supplementary units source:** the EU TARIC web service gives no supplementary units (measure 109). Free options: the UK Trade Tariff's Northern Ireland (XI) API, which mirrors the EU tariff (UK government source, Open Government Licence), or the EU TARIC bulk files (needs CIRCABC access). Which may we use? | `reference/` |
| **Duty estimate rules:** third-country duty 103, or a preference only with its proof in the packet (106 with an A.TR; 142 with an EUR.1, EUR-MED or origin declaration). An origin statement printed on the invoice is not detected yet. | `draft/duty.yaml` |
| **Insurance premium:** insurance certificates give the insured value, not the premium, so no insurance is added yet. Where does the premium appear in your packets? | `draft/valuation.yaml` |
| **Commodity codes for packets without any:** 3 of the 11 corpus lines have no code on their documents. Suggesting one needs the HS suggester (LLM), which is deferred while API credits are saved. | `hs/` (M3) |

## Verification by a broker

| # | What | Where |
|---|---|---|
| 6 | **Verify the 10 corpus `expected.json` files** and set `"status": "verified"`. *Deferred until the application is released for testing (decided 2026-10-17).* Until then the corpus score measures against drafts. Recurring doubts: package kind (filed PC vs documents' JB/PX), origin (filed EU vs BE/DE), the SET_4 second CMR, SET_3 `DOC-01` (are transit declarations transport documents?), SET_7 being an H2 warehousing declaration, and whether a credit note's amount belongs in the invoice total (SET_6). | each packet's `notes.md` lists its doubts |
| 7 | **Bulgarian UI glossary** (DESIGN.md §8) and the bg catalogue wording | `frontend/src/i18n/bg.json` |
| 8 | **EUCDM DE numbers** marked "verify" in the field registry: delivery-terms sub-elements, item price, exporter | `backend/src/docuai/draft/field_keys.py` |
| 9 | **SET_1 `files/11-atr.pdf`** (7 MB) was classified without being read: confirm it is the 10 German A.TRs | `corpus/packets/de-hdpe-granules-road-2024/notes.md` |

## Housekeeping

| # | What |
|---|---|
| 10 | **Anonymise the packets** before `files/`, `reference/` or `recordings/` leave this machine (they are git-ignored until then). |
