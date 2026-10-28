# CMR accuracy and the first holdout run (2026-10-27)

These are measurements. The proposal that followed from them, Haiku 5.5 as the page reader, was decided on 2026-10-28 (docs/decisions/ocr-comparison-m1.md).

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

### Plausibility checks (MASS-05, PKG-03), re-scored from the recordings

Two check-severity rules, with their limits in `checks/tolerances.yaml`:
- **MASS-05**: a gross mass above what the document's transport carries (CMR 50 t, air waybill 150 t), or a whole number shaped like a commodity code (8 or 10 digits from chapter 01–97), or equal to a code printed in the packet.
- **PKG-03**: packages that would weigh under 1 kg each, a count equal to the gross mass (both fields are flagged), or a count shaped like a code.

| Variant | Silent errors before → after (76 reviewed CMRs, 293 values) | All 98 CMRs (381 values) | Correct values newly flagged |
|---|---|---|---|
| Default (Mistral OCR) | 90 → 86 | 96 → 91 | 0 |
| Haiku page reading | 44 → 37 | 59 → 50 | 2 |

- **Caught with Haiku:** 1 920 001 packages (twice), 84 930 and 10 000 packages, the HS code 89429090 read as the gross mass, 100 000 kg and 55 020 kg (5 500) on a CMR, and an 18 kg mass next to 18 packages.
- **The 2 false flags** are the other half of "count equals mass": 10 000 kg next to 10 000 packages, and 18 packages next to 18 kg. Both fields are flagged because the rule can't tell which one was misread.
- **Not caught:** plausible-looking misreads (packages 264 for 33, 42 for 1; masses 1 355 for 1 655, 6 177 for 6 777). Only a second document (PKG-01, MASS-01) or a re-read can catch these.
- Two correct CMR masses (243 617 kg and 311 716 kg) are above the 50 t truck limit. They were already flagged for other reasons, so the rule added no false flag there. On other packets they would be flagged.
- Corpus and synthetic corpus: unchanged (0.917 and 0.996; same findings).

### Stronger page readers: Sonnet 5.5 and Opus 5.5 at medium effort

The same 76 reviewed CMRs, with only the page reader changed. Segmenting and extraction stay
on Mistral Medium and Large. Command: `uv run poe cmr-eval --gold … --live --ocr
anthropic:claude-opus-5-5 --ocr-effort medium` (and the same for Sonnet). All four variants
were re-scored from recordings on the same code, so the plausibility checks above apply to
all of them.

| Page reader | All | Sender | Consignee | Gross mass | Packages | Handwritten | Wrong and not flagged |
|---|---|---|---|---|---|---|---|
| Mistral OCR (default) | 65.2 % | 70.7 % | 68.1 % | 63.5 % | 58.3 % | 27.5 % | 86 |
| Claude Haiku 5.5 | **82.6 %** | **90.7 %** | **86.1 %** | 79.7 % | 73.6 % | 68.6 % | **37** |
| Claude Sonnet 5.5, medium | 75.8 % | 73.3 % | 70.8 % | 77.0 % | 81.9 % | 58.8 % | 62 |
| Claude Opus 5.5, medium | 79.9 % | 78.7 % | 73.6 % | **85.1 %** | **81.9 %** | **70.6 %** | 45 |
| LlamaExtract (earlier CMR app) | 86.7 % | 92.0 % | 94.4 % | 87.8 % | 72.2 % | – | – |

- **The stronger models read numbers better but lose the names.** Opus is the best reader of
  gross mass and package counts, and of handwriting. It loses 9 sender and 12 consignee names
  that Haiku gets right, and wins back only 3.
- **The cause is the layout of the transcript, not misreading.** Sonnet and Opus transcribe
  line by line straight across the page, so a CMR's left column (box 2, consignee) and right
  column (box 7, carrier) are interleaved: "2 Consignee", "Name", "UAB FANTRANSA", "BELRON
  ITALY S.P.A.". Haiku writes each form box as one line, its printed label followed by its
  contents. Mistral Large reads the transcript as a sequence of lines, and with interleaved
  columns it picks the carrier or another party as the sender or consignee. Sonnet also often
  leaves out the printed box labels: only 72 of 100 pages keep the sender box's label,
  against 98 with Haiku and 94 with Opus.
- **Next experiment:** ask the page reader to transcribe box by box, so each form box or
  table cell comes out as one line with its printed label. That is a prompt change in
  `ingest/vision_ocr.py` (then `tools/vision_ocr.py`). It needs a new live run of every reader, because the prompt is part
  of the recording key. If Opus then keeps its number accuracy and gets Haiku's names back,
  it would be the best reader. Until then Haiku is the best overall.
- **Effort:** `GenerationParams.effort` is new, and only the Anthropic adapter sends it. An
  unset effort stays out of the recording key, so the existing recordings still replay.
- **Usage, Sonnet run:** 102 page reads, about 504k input and 448k output tokens. Mistral:
  about 374k input and 31k output tokens on Medium and Large. Opus run: 102 page reads, about
  504k input and 535k output tokens. Mistral: about 440k input and 31k output tokens.

### Second reading of read pages (READ-01), 2026-10-28

The silent errors with Haiku (37 of 293) are plausible misreads, so no plausibility rule
catches them. After extraction, each CMR's key values (gross mass, package count and kind,
sender, consignee; `extract/second_look.yaml`) are read once more by Haiku 5.5 from the page
image plus a zoomed view around each value's line. Code compares the two readings; when
they differ, the value is marked *check* (READ-01). Segmenting and extraction replayed from
the recordings, since the second look runs after them; only the second-look calls were paid.
Command: `uv run poe cmr-eval --gold … --llama … --live` (the page reader is now the default).

| Variant (76 reviewed CMRs, 293 values) | Silent errors | Caught | Correct values newly flagged |
|---|---|---|---|
| Haiku page reading, plausibility checks (before) | 37 | – | – |
| Second look shown the first reading, answers same / different | 30 | 7 | 4 |
| Same, plus a zoomed view of each value's line | 30 | 7 | 4 |
| **Blind second reading** (first reading not shown, code compares), zoomed views | **26** | **11** | **5** |

- **Field accuracy is unchanged** (82.6 %): the second look flags, it never replaces a value.
  Correct-or-flagged goes from 87.4 % to 91.1 %. On all 98 CMRs (381 values) the silent
  errors go from 50 to 34.
- **Shown the first reading, Haiku mostly agrees with it** (76 of 99 calls answered "same"
  for every value). Not showing it removes that anchoring and leaves the comparison to code,
  as rule 5 wants. Names are compared folded, and a name holding the other ("BRT Spa" in
  "BRT Spa Fil 166") counts as the same, so a reading with more or less of the box isn't a
  difference.
- **Caught:** 4 package counts (20 for 24, 44 for 22, 42 for 1, 18 where none is printed),
  3 gross masses (1 800 for 18 000, two invoice amounts read as the mass), and 4 names
  (carrier or other party taken for the sender or consignee, "BIDMARCEI" for "BIOMARKET").
- **The 5 newly flagged correct values:** two are real misreads the gold scoring accepts as
  close enough ("Sud. Commerciа" with a Cyrillic а, "IDL Cressdock" for "Crossdock"); three
  are second readings that took another box (a sender read as the principal named in the
  box, "Polyblend" for "Poliblend").
- **Still silent (26):** 10 are values that weren't read at all (an empty value; the second
  look only checks values that exist). The rest are misreads Haiku repeats in the second
  reading (1 355 for 1 655, 6 177 for 6 777, 264 for 33) and names with more or less of the
  box than the gold label. A different model as second reader would decorrelate the
  misreads: from the earlier Opus page-reading run, comparing its values with Haiku's would
  have caught about 5 more numbers for 3 false flags, but at Opus prices.
- **Usage:** 100 second-look calls per run on Haiku 5.5, about 714k input and 47k output
  tokens (an image of the page and up to five zoomed views per call). Three runs were paid
  while comparing the variants.
- **Corpus:** development 0.910 and synthetic 0.996, unchanged. One READ-01 was raised on
  the development corpus (tr-soap-noodles-sea: the invoice number read once as ASL20079 and
  once as AKK2020000000174), not a forbidden finding.

### LlamaParse as the page reader, 2026-10-28

Is LlamaParse (LlamaCloud's page reader) a cheaper or better alternative to Haiku? Same 76
reviewed CMRs. Mistral was paused, so every variant here extracts with Haiku 5.5 and segments
with Sonnet 5.5; only the page reader changes. Haiku extracts worse than Mistral Large (the
Haiku page reader scores 75.4 % here against 82.6 % with Mistral Large), so compare the rows
with each other, not with the tables above. The LlamaParse reader and the `--segment` /
`--extract` options were a one-off test and were not kept; the recordings stay in
`data/cmr_eval/recordings/lp-*` (git-ignored).

| Page reader | All | Sender | Consignee | Gross mass | Packages | Wrong and not flagged | Price per page |
|---|---|---|---|---|---|---|---|
| Claude Haiku 5.5 | 75.4 % | **88.0 %** | 79.2 % | **64.9 %** | 69.4 % | 63 | about $0.002 |
| LlamaParse `cost_effective` (3 credits) | **76.5 %** | 85.3 % | **84.7 %** | **64.9 %** | **70.8 %** | **59** | $0.00375 |
| LlamaParse `agentic` (10 credits) | 73.4 % | 85.3 % | **84.7 %** | 58.1 % | 65.3 % | 66 | $0.0125 |

- **No gain worth a second provider.** `cost_effective` is level with Haiku (3 more of 293
  values right, within noise) at about twice the price; `agentic` is worse and six times the
  price. Haiku stays the page reader.
- LlamaParse writes each CMR box as a table row, label then contents, which helps consignee
  names. Its boxes for table cells are often in the wrong place, so citations and the second
  look's zoomed views would point at the wrong area.
- Prices: LlamaCloud $1.25 per 1 000 credits; Haiku 5.5 $0.10 / $0.50 per million input /
  output tokens (about 4.6k input and 3.5k output tokens per page).
- **Usage:** LlamaCloud 1 300 credits (100 pages per tier), about $1.60. Anthropic: Sonnet
  segmenting and Haiku extraction for three runs.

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
