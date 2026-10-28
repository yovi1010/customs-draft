# Splitting files into documents: per-page cues, boundaries in code (2026-10-28)

**Decision:** the segment model describes every page (`segment_pages.v1`); code groups pages
into documents from those descriptions (`extract/boundaries.py`, weights in
`extract/segment_rules.yaml`). This replaces `segment_file.v1`, where one call per file
returned page ranges with a type. The segment model role is unchanged
(`settings.segment_model`, `mistral:mistral-medium-latest`).

## The problem

`segment_file.v1` saw the first 40 lines of every page and answered with page ranges. The
model did the grouping itself, so:
- long files split differently between runs and readers (an 8-page invoice file into 3
  documents instead of 2; an export + transit declaration kept as one document);
- the evidence that decides a boundary (a printed "Page 2 of 3", the same invoice number
  on both pages) was invisible when it sat below line 40 (page numbers are usually in the
  foot), and the decision could not be explained or tuned;
- one wrong range (a gap or an overlap) turned the whole file into one `other` document.

## What practice says

Splitting a stream of pages into documents is studied as *page stream segmentation* (PSS).
- It is framed as a per-page decision: does this page start a new document or continue the
  one before? (Wiedemann & Heyer 2019; Heidenreich et al., *Large Language Models for Page
  Stream Segmentation*, 2024, arXiv:2408.11981, with the TABME++ benchmark.)
- The strongest signals are on the page: a first-page look (letterhead, title, form
  header), printed page numbering ("page 1 of 3"), the document's own reference number on
  each page, the issuer, continuation cues ("continued", "carried forward", a table
  without its header), and a type change. OCR quality matters a lot (TABME++).
- Production splitters (cloud IDP "classify then split" pipelines) classify each page,
  then group consecutive pages with rules, and send only uncertain boundaries for a
  second look or a human.
- It is scored on boundaries (precision/recall of document starts) and on whole files
  split exactly right, separately from the type.

## What we do

1. **Perceive per page.** The model returns, for every page, the type of the document the
   page belongs to (with certainty), whether the page starts with a heading, the printed
   page number and page count, the document's own reference numbers, the issuer, and a
   continuation flag. No comparison and no grouping in the prompt (rule 5).
2. **Each page is seen whole enough.** A page shows its first 45 and last 10 lines (page
   numbers and "carried forward" sit at the foot). Files longer than 6 pages go in windows
   of 6 pages, called concurrently; a 1–6 page file is still one call.
3. **Decide in code.** For every page after the first, the cues between it and the page
   before are added with the weights in `segment_rules.yaml`; a sum above 0 starts a new
   document. Printed page numbers and shared/different reference numbers weigh most; a
   type change counts fully only when the page has a heading, so terms and conditions or
   an annex typed `other` stay with their document. The document's type is a vote of its
   pages, the first page counting most. References are compared on letters and digits
   only, issuers on their words; that is code comparing extracted values, not reading text.
4. **Same guarantees.** Documents are contiguous and cover every page once by
   construction. An answer that misses or repeats a page, or names a type outside the
   registry, still makes the whole file one `other` document with a problem.
5. **Not done (yet).** A second, constrained look at low-margin boundaries. Add it only
   when the corpus shows boundaries near the threshold that the cues get wrong.

## Results (development packets, Haiku 5.5 as the page reader)

`uv run poe corpus --live --ocr anthropic:claude-haiku-5-5 [--segment …] --tag …`; before =
`segment_file.v1` replayed on the same OCR (tag `before-haiku`; the earlier
`ocr-haiku55-mistral` run). The boundary metric is new (`tools/corpus_score.py`): a
document start inside a file, page 1 not counted; 76 files, 7 expected inner starts.

| Segmenter | Doc types (of 85) | Boundaries found / extra / missed | Files split right | Fields |
|---|---|---|---|---|
| `segment_file.v1`, Mistral Medium | 0.835 (71) | 4 / 0 / 3 | 73/76 | 0.910 |
| `segment_pages.v1`, Mistral Medium | **0.847** (72) | 4 / 9 / 3 | 73/76 | 0.910 |
| `segment_pages.v1`, Haiku 5.5 | 0.812 (69) | 5 / 10 / 2 | 72/76 | 0.910* |
| `segment_pages.v1`, Sonnet 5.5 | **0.847** (72) | 5 / 10 / 2 | 72/76 | 0.910* |

\* Mistral's API budget ran out during the work (paused until 2026-11-01). With a Claude
segmenter, documents whose split or type changed could not be extracted (Mistral Large);
those extractions failed per document and the run still scored types and boundaries.
Field accuracy for changed splits is therefore not measured yet.

- Fixed: the export + transit declaration file (`be-pvc-granules-no-cmr`, 08) now splits
  into its two documents with every reader.
- Most "extra" boundaries are files `expected.json` (status draft) probably gets wrong:
  `de-hdpe-granules` 11-atr.pdf prints ten different A.TR numbers (A 465994, A 465995, …)
  and is now ten A.TR documents (9 extra starts); `mx-expandable-polystyrene` 06 (Sonnet)
  is two certificates of analysis for two lots (40C02827A, 40C02927B). A broker should
  confirm before the expectations change.
- Still wrong with every reader: `de-hdpe-granules` 06 (expected three single pages; page 2
  prints the same MRN as page 1, so it is read as its continuation), `tr-soap-noodles-sea`
  01 pages 3-8 (an e-mail thread and photo pages: little printed evidence).
- Haiku 5.5 typed the first page of a two-page transit declaration as an export declaration
  (`be-pvc-granules-road` 09), which then split; Sonnet did not.

**Stability** (segmenter called twice without recordings on the three longest files:
`tr-soap-noodles-sea` 01 (8 pages), `tr-perlite-filter-aid` 10 (9), `de-hdpe-granules` 08
(6)): Sonnet 5.5 gave identical splits both times; Haiku 5.5 differed on the 8-page file
(1|2|3-8 vs 1|2-8); Mistral Medium differed on the same file (two calls). The grouping is
deterministic; the model's perception of weak pages is not.

**Cost** (segmentation of the 76 files once, this prompt): Haiku 5.5 355k in / 26k out
(about $0.05); Sonnet 5.5 355k in / 12k out (about $0.83); Mistral Medium 223k in / 14k out.

**Recommendation:** Sonnet 5.5 as the segment model (`DOCUAI_SEGMENT_MODEL=
anthropic:claude-sonnet-5-5`): document types as good as Mistral Medium, the most stable on
long files, its extra boundaries are real separate certificates. Haiku 5.5 is 15x cheaper
but loses 3 document types and is less stable. Switching the decided default is a separate
change after the full pipeline is re-recorded.

## Open

- Re-record with the decided models once Mistral is available again (2026-11-01): the
  default corpus run (Mistral OCR), the synthetic packets, and the committed `syn-basic-fca`
  recordings that the web smoke test replays (`uv run poe corpus-synthetic --live --packet
  syn-basic-fca`). Until then `uv run poe corpus` reports `not_recorded` and the web smoke
  test cannot replay the segmentation call. Save the baselines after that run.

**Switched 2026-10-28:** `segment_model` defaults to `anthropic:claude-sonnet-5-5`. The dev corpus with the final setup (Haiku page reading, Sonnet segmenting, Mistral Large extracting, second look) scores fields 0.924, document types 0.847, findings precision 1.000; synthetic 0.998 (one CMR not yet re-extractable, see docs/open-inputs.md).
