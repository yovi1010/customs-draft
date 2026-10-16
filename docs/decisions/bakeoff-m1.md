# M1 model bake-off (2026-10-16)

**Decision:** segment with `mistral:mistral-medium-latest`, extract with
`mistral:mistral-large-latest` (`DOCUAI_SEGMENT_MODEL`, `DOCUAI_EXTRACT_MODEL`).
OCR stays on `mistral-ocr-latest`; an OCR comparison is still open (see below).

## Setup

- The 7 development packets (holdout not used), scored against `expected.json` files that
  are still **draft**: not broker-verified, so small differences are noise.
- Same prompts (`segment_file.v1`, `extract_invoice.v1`) and schemas for every model.
  Strict JSON-schema output on both providers. No `temperature` (the GPT-5 family rejects it).
- Same Mistral OCR text for every model. Each role is configured as `provider:model`.
  Each run: `uv run poe corpus-record --segment … --extract … --tag …`.

## Results

Field accuracy is over the scored fields of the 7 packets. Document-type accuracy is over
85 expected documents. Tokens are LLM tokens for the whole run (OCR not included).

| Segment | Extract | Fields (before) | Fields | Doc types | Input tok | Output tok |
|---|---|---|---|---|---|---|
| mistral-small | mistral-large | 0.634 | 0.634 | 0.765 | 173k | 11.3k |
| mistral-medium | mistral-medium | 0.524 | 0.634 | **0.824** | 170k | 8.3k |
| mistral-medium | mistral-large | – | **0.648** | **0.824** | 170k | 9.7k |
| mistral-medium | gpt-5.4-mini | – | **0.648** | **0.824** | 176k | 6.4k |
| mistral-medium | gpt-6-luna | – | 0.621 | **0.824** | 176k | 13.1k |
| gpt-5.4-mini | gpt-5.4-mini | 0.510 | 0.641 | 0.812 | 171k | 6.5k |
| gpt-5.4-mini | gpt-5.5 | 0.490 | 0.600 | 0.812 | 171k | 13.9k |
| gpt-5.5 | gpt-5.5 | 0.490 | 0.600 | 0.776 | 169k | 18.9k |
| gpt-6-luna | gpt-6-luna | 0.497 | 0.621 | 0.812 | 169k | 16.9k |
| mistral-small | gpt-5.5 | 0.497 | 0.607 | 0.765 | 181k | 15.3k |

"Before" is the score before the extraction rules described below. Latency is not
compared: a live run reuses recordings that already exist, so the measured times cover
different subsets of calls.

## What the first round showed

At first the OpenAI models scored far lower (0.49–0.51), but not because they read
documents worse. The headers of the answers were identical. The models differed on one
rule of the prompt: "never compute, convert or infer; do not use a value from another
field or another row". GPT models follow it. Mistral breaks it in useful ways: it copies
the invoice's total weights into its only goods row, and repeats "22,50 MT" as net mass.
The draft expectations reward that.

So the work belonged in code, not in the model choice (LLMs perceive, code decides).
Commit `154414c` derives these values, with lineage:

- the only goods row of an invoice takes the invoice's gross mass, net mass and package count;
- a quantity in a mass unit is the row's net mass;
- a quantity in a packaging unit is the row's package count.

After that change every model scores between 0.60 and 0.65. The ranking comes from
segmentation (document-type accuracy) more than from extraction.

## Why this pair

It ties for the best scores, it needs one provider and one key (Mistral already does
OCR), and it changes only the segment model from the M0 starting point. gpt-5.4-mini
extracts just as well with fewer output tokens. It stays the first alternative if
cost or rate limits matter.

## Still open

- **Units printed only in a column heading** (e.g. `QUANTITY (MT)`). The prompt asks for
  the unit "next to the number", so strict models report none. Plan: prompt v2, where
  the unit may come from the heading, with its own line citation. Then a re-record and
  this comparison again.
- **A currency printed only as a sign** (`$`). Mistral reports `USD` from elsewhere on
  the page; GPT reports `$`. Mapping a sign to a code is a code decision. Today a `$`
  stays unresolved.
- **OCR comparison** (a vision model reading page images, LlamaParse later) is not done.
- **Holdout packets** are scored only at the end of the milestone.
