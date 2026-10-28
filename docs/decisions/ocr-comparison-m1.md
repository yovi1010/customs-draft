# OCR comparison, M1 (2026-10-17 to 2026-10-28)

**Decision (2026-10-28): switched.** Pages without a usable text layer are read by Claude
Haiku 5.5 from the page image (`ingest/vision_ocr.py`, `DOCUAI_OCR_MODEL`, default
`anthropic:claude-haiku-5-5`). Mistral OCR and its adapter were removed (one path, rule 6).
See the last section.

**Earlier decision (2026-10-17):** Mistral OCR stays the OCR provider. The comparison was
stopped after one candidate on request (cost); it could be resumed with `uv run poe corpus
--live --ocr provider:model --tag …` (then `tools/vision_ocr.py`, an experiment).

**Measured** on the 7 development packets: a vision LLM (mistral-medium) reading the page
images replaces Mistral OCR on the pages without a usable text layer; everything else is
the default pipeline. Scored against draft expectations.

| OCR | Fields | Document types | Finding precision |
|---|---|---|---|
| Mistral OCR (default) | **0.917** | **0.859** | 0.846 |
| mistral-medium, page images | 0.897 | 0.835 | **0.923** |

- The vision model read the tr-expanded-perlite CMR that Mistral OCR turned into invented
  text (its DOC-01 false finding disappears), but lost fields on mx-expandable-polystyrene
  and soap-noodles, and its line boxes are coarse (citations highlight roughly).
- Not run: gpt-5.4-mini as OCR; LlamaParse (later).

The run also showed a segmentation weakness, fixed independently: a split that stopped
before the last page discarded the whole file's split; now the trailing pages join the last
document (`extract/segment.py`, `complete_trailing_pages`).

## 2026-10-19: Claude Haiku 5.5 as vision OCR

**Recommendation: keep Mistral OCR as the provider for now; Haiku 5.5 is the strongest
candidate so far and the first one worth switching to.** Make the switch its own change
once the be-pvc e-invoice regression below is understood and the run is repeated with the
decided segment/extract models (which needs Mistral credits back, about 2026-10-26).

**Measured** on the 7 development packets with only the OCR different: segment and
extract are Claude Haiku 5.5 in both runs (Mistral and OpenAI were blocked, so the decided
models could not read the new OCR text). The baseline is the `haiku55-haiku55` run on
Mistral OCR text, re-run live on the same code so its HS recordings are complete. Haiku
reads the 87 pages without a usable text layer (`uv run poe corpus --live --ocr
anthropic:claude-haiku-5-5 --segment anthropic:claude-haiku-5-5 --extract
anthropic:claude-haiku-5-5 --tag ocr-haiku55`). (No longer runs as written: since extract_invoice.v3 (2026-10-20) the invoice schema is over Anthropic's grammar limit and Settings refuses an Anthropic extract model; a repeat uses the decided extract model.) The Anthropic adapter took the vision
schema and the page images without changes.

| OCR (segment + extract: Haiku 5.5) | Fields | Document types | Findings precision / recall | BG415A complete | Commodity codes exact |
|---|---|---|---|---|---|
| Mistral OCR (default) | 0.862 (125/145) | 0.788 (67/85) | **0.800** (3 of 15 forbidden) / 1.000 | **4/7** | 10/11 |
| Claude Haiku 5.5, page images | **0.883** (128/145) | **0.812** (69/85) | 0.765 (4 of 17 forbidden) / 1.000 | 3/7 | 10/11 |

OCR cost and line boxes on the same 87 pages (box agreement: Haiku or mistral-medium lines
whose text occurs exactly once in the packet's Mistral OCR output, compared with that
line's box):

| OCR | Tokens in / out | Cost | Lines | Median box height | Median vertical offset from Mistral OCR | Median IoU |
|---|---|---|---|---|---|---|
| Mistral OCR | (per page) | — | 2,755 (block boxes split evenly by line) | 1.4 % of page | — | — |
| Claude Haiku 5.5 | 307k / 217k | about $0.14 ($0.0016 per page) | 3,294 | 1.3 % | **0.6 %** (p90 8.1 %), 460 lines matched | **0.36** |
| mistral-medium (2026-10-17 run) | 202k / 265k | — | 4,766 | 2.0 % | 6.5 % (p90 26 %), 422 lines matched | 0.00 |

- **Handwritten / poor scans.** Haiku reads the tr-expanded-perlite CMR that Mistral OCR
  turned into invented Ukrainian text: the CMR is now classified as a CMR, the DOC-01 false
  finding disappears and the country of dispatch (TR) is found (packet 0.824 → 0.882). On
  de-hdpe it fixes the package count (17 → 935), SOFIA and one transit-declaration split
  (0.824 → 0.941); on mx-expandable-polystyrene two more documents get the right type.
- **Regression.** On be-pvc-granules-road the faint Turkish e-invoice (e-FATURA) is
  classified as a commercial invoice instead of an e-invoice; its own packages and gross
  mass (written "16 KAP … 22.640 BRUT" on the scan, against 18 bags and 22,840 kg
  elsewhere) then compete with the real invoice and raise MASS-01, MASS-02 and VAL-01. Mistral
  OCR reads the same line equally poorly, so this is a classification difference, not a
  misread number. One BG415A also lost a commodity code (format) and de-hdpe a line's gross
  mass and value; field scores on those packets did not drop.
- **Citations.** Haiku's line boxes are far more usable than mistral-medium's: half of the
  matched lines sit within 0.6 % of the page height of Mistral's box (about a third of a text
  line), against 6.5 % (several lines off) for mistral-medium. They are still estimates, not
  measured glyph boxes: one line in ten is off by 8 % or more.
- **Cost.** Haiku OCR on the corpus costs about $0.14 in tokens; segment/extract on the new
  text dominate the run cost, as before.
- **Caveat.** Both runs use Haiku 5.5 for segment and extract (corpus 0.862 vs 0.917 for
  the decided mistral-medium/mistral-large); the OCR difference may be smaller or larger
  with the decided models. Expected values are drafts.

## 2026-10-27: Haiku 5.5 page reading with the decided segment/extract models

**Recommendation: switch the OCR for pages without a usable text layer to Claude Haiku 5.5,
as its own change, right after one small fix.** The fix is that a package count printed with
a word ("935 BAGS") is dropped (details below). That fix applies whatever the OCR is. On the
development corpus the switch is roughly neutral. The case for switching comes from the CMR
evaluation (docs/decisions/cmr-eval-2026-10.md): 65 % → 83 % field accuracy on 76
hand-checked CMRs, and 28 % → 71 % on handwritten values. The corpus has few scans, so it
can't show that gain, but it does show that nothing breaks badly on full packets.

**Measured** on the 7 development packets. Both runs use the decided models: Mistral Medium
for segmenting, Mistral Large for extraction, and the default HS and services models. Only
the OCR of pages without a usable text layer differs. Command: `uv run poe corpus --live --ocr
anthropic:claude-haiku-5-5 --tag ocr-haiku55-mistral`, run once. The baseline is the
replayed default `uv run poe corpus`. Both runs were re-scored from recordings on the same
code and gave identical numbers.

| OCR (decided segment/extract) | Fields | Document types | Findings precision / recall | BG415A complete | Commodity codes exact |
|---|---|---|---|---|---|
| Mistral OCR (default) | **0.917** (133/145) | **0.859** (73/85) | 0.938 (2 of 32 forbidden) / 1.000 | 6/7 | 10/11 |
| Claude Haiku 5.5, page images | 0.910 (132/145) | 0.835 (71/85) | **0.967** (1 of 30 forbidden) / 1.000 | 6/7 | **11/11** |

Per packet (fields; other changes):

| Packet | Default | Haiku | What changed |
|---|---|---|---|
| be-pvc-granules-no-cmr-road | 0.882 | 0.882 | The export declaration (2 pages: export + transit) is kept as one document, so it counts as 1 doc-type miss more |
| be-pvc-granules-road | 0.941 | 0.941 | **The e-invoice regression is gone.** The e-FATURA is typed `e_invoice`, so MASS-01, MASS-02 and VAL-01 don't fire. One CIT-01 (incoterm citation) fewer |
| de-hdpe-granules-road | 0.882 | 0.824 | Package count 935 → 990 and the line's count lost (see below). SOFIA now right (was "SOFİA"). The transit declaration's third page is typed as an export declaration instead of "other" |
| mx-expandable-polystyrene-sea | 0.956 | 0.933 | Package count 40 → 36: one packing list's total is read as 16 (a row count) instead of 20 |
| tr-expanded-perlite-road | 0.882 | **0.941** | The CMR is read: typed CMR, country of dispatch TR found, the false DOC-01 disappears |
| tr-perlite-filter-aid-road | 0.867 | 0.867 | One more finding raised, none forbidden |
| tr-soap-noodles-sea | 0.941 | 0.941 | The commodity code is now exact. The place reads "Port of Varna" instead of "Port of Vama" (still scored as a miss against "VARNA"). The 8-page invoice file is split into 3 documents instead of 2 (2 doc-type misses) |

- **Package counts with a word are dropped.** This causes de-hdpe's loss. On Haiku's text,
  Mistral Large returns the packing list and CMR counts as "935 BAGS" and "935 PACKAGES"
  instead of "935". The count normaliser (`draft/slots.py`, `normalize_value` for
  `ValueKind.COUNT`) can't read either, so both are dropped. The bill of lading's 990 then
  wins. This is a general gap: any document can print a count next to its package kind. The
  fix belongs in slot normalisation (or the extract schema's instructions), not in the OCR.
  Once it is fixed, de-hdpe should get 935 back from the packing list and the CMR. The ATR
  ("Anzahl Säcke 990") will then compete, so check that by replaying. It is free now that the
  recordings exist.
- **Document types −2** come from splitting differences on long multi-document files
  (soap-noodles' invoice file, be-pvc's export/transit file). They don't change any declared
  value.
- **Usage of the paid run.** 97 new Mistral calls: about 205k input and 22k output tokens
  (Medium 54 calls, Large 43). There were 7 new Haiku page reads; the rest came from the
  2026-10-19 recordings. Every other call was replayed.
- **Caveat.** The expected values are drafts, and the corpus is mostly typed PDFs. The CMR
  evaluation is the stronger evidence for scans and handwriting.

## 2026-10-28: switched to Haiku 5.5 page reading

**Decided by the user:** accuracy matters most, and customers pay the tokens, so cost is
secondary. The CMR evaluation (docs/decisions/cmr-eval-2026-10.md) is the main evidence:
65.2 % → 82.6 % on 76 hand-checked CMRs, handwriting 27.5 % → 68.6 %. On the development corpus it
is about neutral (the 2026-10-27 run above).

- **One path.** The vision reader moved from `tools/vision_ocr.py` into the backend
  (`ingest/vision_ocr.py`) as the production `OcrProvider`. OCR is a `provider:model` role
  like the others (`DOCUAI_OCR_MODEL`); `ingest` now calls models through the LLM client
  (ARCHITECTURE.md §13). The Mistral OCR adapter and its tests are deleted.
  `uv run poe corpus --ocr …` and `uv run poe cmr-eval --ocr …` pick another page reader on
  the same code.
- **Recordings replay for free.** The request (prompt, schema, parameters, 150 dpi PNG) is
  byte-identical to the experiment's, so the existing recordings answer it. Replaying the
  development corpus with the new default gives exactly the `ocr-haiku55-mistral` numbers:
  fields 0.910 (132/145), document types 0.835, findings precision 0.967, recall 1.000,
  commodity codes 11/11.
- **Baselines.** The development baseline moves to the Haiku numbers: de-hdpe 0.882 →
  0.824 and mx-expandable-polystyrene 0.956 → 0.933 (the package-count losses described in
  the 2026-10-27 section), tr-expanded-perlite 0.882 → 0.941. The synthetic corpus is
  unchanged (0.996, the same findings); its two scanned packets were recorded once with
  Haiku (2 page reads, plus their segmenting and extraction on Mistral).
- **Trace.** The page reader's calls are now in the packet trace as the `ocr` stage
  (`/debug/packets/{id}`, the Preparation summary), with their tokens.
- **Photos.** A photo whose long edge is over 2600 px is scaled to 2000 px before it is
  sent; providers limit image size and scale large images down themselves anyway. No
  corpus or CMR image is that large, so no recording changed.
- **Boxes.** Citations on read pages highlight roughly (the box measurements above); a line
  whose box is empty or inverted gets no polygon.
