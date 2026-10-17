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
