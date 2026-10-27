# CMR accuracy and the first holdout run (2026-10-27)

**No decision yet.** These are measurements. The proposal that follows from them (Haiku 5.5 as the page reader) is listed in docs/open-inputs.md.

## CMR accuracy against a hand-checked set

**Set:** 100 real CMRs from T2 shipments (the earlier CMR-reader project, `Bunasta/DE T2 2`). Each one has hand-checked labels in `cmr_benchmark/out_full/gold_labels.json`; 78 of them are reviewed.
- The documents stay outside this repository.
- Recordings and reports are in `data/cmr_eval/` (git-ignored).
- Tool: `uv run poe cmr-eval`.

**Method:**
- Each CMR's page image goes through DocuAI's production pipeline as a one-file packet.
- Scoring uses the earlier project's rules, reimplemented, so that its LlamaExtract results compare like for like.
- Fields scored: sender name, consignee name, gross mass and package count.
- Countries aren't comparable. DocuAI reads the country of *dispatch* (from the taking-over place), not the sender's address country, and has no consignee-country field.

### Accuracy, 76 reviewed CMRs, 4 fields (293 values)

| Reader | All | Sender | Consignee | Gross mass | Packages | Handwritten values |
|---|---|---|---|---|---|---|
| DocuAI default: Mistral OCR, Mistral Medium segment, Mistral Large extract | 65.2 % | 70.7 % | 68.1 % | 63.5 % | 58.3 % | 27.5 % |
| DocuAI, Claude Haiku 5.5 reads the page images (segment and extract unchanged) | **83.3 %** | 90.7 % | 86.1 % | 82.4 % | 73.6 % | 70.6 % |
| Earlier CMR app: LlamaExtract `cost_effective`, with a second look at boxes 1–2 | 86.7 % | 92.0 % | 94.4 % | 87.8 % | 72.2 % | – |

### Usage per 100 CMRs

| Variant | Mistral | Haiku |
|---|---|---|
| Default | Mistral OCR 92 pages; about 440k input and 25k output tokens on Mistral Medium and Large | – |
| Haiku page reading | about 390k input and 28k output tokens on Mistral Medium and Large | 464k input / 349k output tokens |

### What it shows

- **Mistral OCR is the weak link on CMRs.** Phone photos and handwriting break it: on handwritten values DocuAI's default gets 28 %, against 71 % with Haiku page reading. This matches the 2026-10-19 OCR comparison (docs/decisions/ocr-comparison-m1.md).
- **Silent errors stay high, even with Haiku: 44 of 293 values.** These are wrong values that aren't marked for a check. Several are implausible on their face, such as a package count of 1 920 001, or a gross mass that is an HS code (89429090). A plausibility check would catch them.
- **The remaining gap to LlamaExtract** is in consignee names and gross mass.

## First holdout run

Command: `uv run poe corpus --holdout --live`. These are 3 packets never used for tuning. Run on `main` plus the fix that stops invalid answers from being cached.

| Packet | Field accuracy |
|---|---|
| be-pvc-granules-extra-cmr-road-2024 | 0.941 |
| cn-phosphoric-acid-sea-2020 | 0.962 |
| tr-soap-noodles-road-2020 | 0.312 |
| **All** | **0.780** (development set: 0.917) |

- **tr-soap-noodles-road** lost every goods line: segmentation typed its commercial invoice as "other".
- That is not tuned away here, because these are holdout packets. The general gap is that changing a document's type in the app doesn't re-read the document (docs/open-inputs.md, Known gaps).
- **Usage:** 61 LLM calls, 170k input and 21k output tokens, plus OCR of the scanned pages.
