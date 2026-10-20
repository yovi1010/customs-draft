# OCR comparison, M1 (2026-10-17): stopped early to save costs

**Decision:** Mistral OCR stays the OCR provider. The comparison was stopped after one
candidate on request (cost); it can be resumed with `uv run poe corpus --live --ocr
provider:model --tag …` (`tools/vision_ocr.py`, an experiment outside the production path).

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
