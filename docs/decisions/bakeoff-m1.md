# M1 model bake-off (2026-10-16)

**Decision:** segment with `mistral:mistral-medium-latest`, extract with
`mistral:mistral-large-latest` (`DOCUAI_SEGMENT_MODEL`, `DOCUAI_EXTRACT_MODEL`).
OCR stays on `mistral-ocr-latest`; an OCR comparison is still open (see below).

## Setup

- The 7 development packets (holdout not used), scored against `expected.json` files that
  are still **draft**: not broker-verified, so small differences are noise.
- Same prompts (`segment_file.v1`, `extract_invoice.v1`; re-run with `extract_invoice.v2`,
  see below) and schemas for every model.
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

## Re-run with `extract_invoice.v2` (units in column headings)

v2 lets the unit come from the heading of the number's table column (e.g. `QUANTITY (MT)`),
cited on its own line (`unit_line`). All pairs re-recorded on the same OCR text.

| Segment | Extract | Fields v1 | Fields v2 | Doc types | Output tok |
|---|---|---|---|---|---|
| mistral-small | mistral-large | 0.634 | 0.641 | 0.765 | 11.4k |
| mistral-medium | mistral-medium | 0.634 | 0.628 | **0.824** | 8.7k |
| mistral-medium | mistral-large | 0.648 | **0.641** | **0.824** | 9.9k |
| mistral-medium | gpt-5.4-mini | 0.648 | **0.641** | **0.824** | 6.5k |
| mistral-medium | gpt-6-luna | 0.621 | 0.628 | **0.824** | 12.6k |
| gpt-5.4-mini | gpt-5.4-mini | 0.641 | **0.641** | 0.812 | 6.6k |
| gpt-5.4-mini | gpt-5.5 | 0.600 | 0.628 | 0.812 | 15.0k |
| gpt-5.5 | gpt-5.5 | 0.600 | 0.628 | 0.776 | 19.5k |
| gpt-6-luna | gpt-6-luna | 0.621 | 0.628 | 0.812 | 16.3k |
| mistral-small | gpt-5.5 | 0.607 | 0.621 | 0.765 | 16.3k |

- The heading unit now reaches the draft for the strict models: gpt-5.5 reports `MT`
  for `be-pvc-granules-road-2024`, so the row unit is `TNE` (+2 fields on each gpt-5.5 run).
  Mistral already read it.
- The spread is now 0.62–0.64. The decision stands.
- The drops are not about units:
  - `tr-soap-noodles-sea-2020`: the invoice prints a row of 18.700,00, a credit note of
    118,80 and a total of 18.581,20, and the draft expects 18.581,20 on the row.
    mistral-large now reports the printed 18.700,00 in 3 of 4 samples (it is not
    deterministic: 4 samples of the same call scored 0.706, 0.765, 0.647 and 0.706).
    Spreading an invoice-level credit note over rows is a code decision that is still
    missing.
  - `de-hdpe-granules-road-2024`: the supplier's own invoice prints `GROSS WEIGHT 253.305`
    with `MT` on the next line. v2 now gives that unit, and with the document's `,`
    decimal separator it parses as 253 305 t. The header gross mass was already wrong in
    v1 (another document's value), but now it is wrong by a factor of 1000. Reading the
    decimal separator per value, or a plausibility check, is open.
- The baseline was not saved: `tr-soap-noodles-sea-2020` is below 0.765.

## Still open

- ~~A credit note or discount at invoice level~~: fixed after this record. The invoice extractor reports adjustments, and projection step 6 allocates deductions to the lines (`tr-soap-noodles-sea-2020` back to 0.765).
- **An ambiguous mass number** (`253.305 MT` in a `,` document) is parsed with the document's
  separator and comes out 1000 times too large (see above).
  The value comes from another company's invoice in the packet; the packing-list extractor
  (precedence for masses) and MASS-02 are the fix, not a separator guess.
- **A currency printed only as a sign** (`$`). Mistral reports `USD` from elsewhere on
  the page; GPT reports `$`. Mapping a sign to a code is a code decision. Today a `$`
  stays unresolved.
- **OCR comparison** (a vision model reading page images, LlamaParse later) is not done.
- **Holdout packets** are scored only at the end of the milestone.

## Claude Haiku 5.5 (2026-10-19)

New adapter `anthropic:` (Messages API, official SDK, JSON-schema output, adaptive thinking
at the default effort). Same prompts (`extract_invoice.v2`) and OCR text; Mistral and OpenAI
were blocked during the run, so every segment call that was not Haiku came from recordings.

| Segment | Extract | Fields | Doc types | HS exact | Input tok | Output tok |
|---|---|---|---|---|---|---|
| mistral-medium | mistral-large (current) | **0.917** | **0.859** | **8/11** | 307k | 27k |
| mistral-medium | claude-haiku-5-5 | 0.862 | **0.859** | 2/11 | 472k | 64k |
| claude-haiku-5-5 | claude-haiku-5-5 | 0.862 | 0.788 | 2/11 | 599k | 83k |

- Most of the gap is one known pattern: Haiku follows the "never use a value from another
  row" rule strictly, like gpt-5.5. `mx-expandable-polystyrene-sea-2023` prints one HS code
  (`39031100`) and per-row package counts in places Haiku doesn't attach to every row, so it
  loses 5 codes and 6 package counts. mistral-large and gpt-5.4-mini copy them.
  Spreading a single printed code over the rows is a code decision (as for masses in
  `154414c`), not a model choice.
- Other differences: `packages_kind` and an `EXW` incoterm missed on two packets, one
  wrong package count (17 for 935) that raises a forbidden MASS-02.
- Segmentation with Haiku is clearly worse (0.788 against 0.859).
- Output tokens include thinking. Estimated cost of both runs together: under US$0.20 at
  $0.10 / $0.50 per million tokens.

**Decision:** unchanged. Haiku 5.5 is the cheapest candidate and worth re-running once the
single-printed-code rule is in code; it is not used for segmentation.

## HS suggester in the pipeline (2026-10-19)

The suggester (`hs_candidates.v1`, `hs_choose.v1`) now runs for every line without a
valid code. Measured with Claude Haiku 5.5, the only model with credits; segment and
extract replayed from the decided pair's recordings; Mistral and OpenAI blocked.

| HS model | Knowledge | Commodity codes exact | BG415A complete | HS calls | Tokens in / out |
|---|---|---|---|---|---|
| none (before) | – | 8/11 | 3/7 | 0 | – |
| claude-haiku-5-5 | all sources | **10/11** | **6/7** | 6 | 58k / 5.7k |
| claude-haiku-5-5 | without WCO notes | **10/11** | **6/7** | 6 | 50k / 7.2k |

- Three lines reach the suggester. Two get the filed code; the third
  (`de-hdpe-granules-road-2024`, "PE - HDPE PIPE - HOSTALEN CRP100 BLACK", filed
  3901209000) is read as plastic pipe and gets 3917219090 in both runs. Its invoice prints
  390120, which extraction doesn't pick up.
- Field accuracy is unchanged (0.917): commodity codes are scored on their own.
- The WCO notes made no difference on these 3 lines. That is too few to decide §17.2;
  the holdout and synthetic packets come next.

**Decision:** `DOCUAI_HS_MODEL=anthropic:claude-haiku-5-5` provisionally, until a
stronger model can be compared.

## HS knowledge: word search plus meaning search (2026-10-19)

All 318,226 passages now have a vector from a local multilingual model
(paraphrase-multilingual-MiniLM-L12-v2 through fastembed, 384 dimensions; about 3 hours
on a laptop CPU). Search merges word matches and meaning matches by reciprocal rank.

| Retrieval | Commodity codes exact | BG415A complete |
|---|---|---|
| words only | 10/11 | 6/7 |
| words + meaning | 9/11 | 6/7 |

- The one difference is the soap-noodles line: Haiku chose 3401209000 (soap "in liquid or
  paste form", per the CN note it cited) while its own reasoning says that subheading is
  for liquids. Three earlier calls on this line chose the filed 3401201000. One sample
  per line can't tell model noise from a retrieval effect.
- Meaning search finds more German rulings for "Expanded Perlite" (DEBTI15638/23-1,
  DEBTI17497/24-1) and the CN note for 6806 20 10. For the HDPE line ("PE - HDPE PIPE -
  HOSTALEN CRP100 BLACK", mostly a brand) its notes are worse (copper, wood).
- Three lines are too few to decide. An HS evaluation set (real goods descriptions with
  known codes, several samples per line) is the next step before tuning retrieval.

**Decision:** keep both lists (the architecture's design); measure on an HS evaluation set.

## HS evaluation set: retrieval and WCO notes (2026-10-19)

`corpus/hs_eval/cases.yaml` (version 2): 58 goods lines with their 10-digit TARIC code and
date, in 33 chapters. 11 are the development corpus lines (filed codes); 47 are written like
invoice lines (abbreviations, brands; English, German, Bulgarian, Turkish, French, Italian),
each code checked with the TARIC web service on 2026-10-01. None is taken from a BTI ruling
(a case that is lists the ruling under `exclude`, and retrieval never shows it). Holdout
lines are not used. `uv run poe hs-eval` runs the production suggester on every case,
3 samples each (the sample index is part of the model call's recording key; knowledge
and TARIC lookups are shared), and replays offline from `corpus/hs_eval/recordings`
(local, gitignored like the corpus recordings: they hold WCO text).

claude-haiku-5-5, 174 samples per row (58 cases × 3):

| Knowledge search | WCO notes | Exact 10 | 6 digits | Top 3 | No answer | Agreement | Tokens in / out |
|---|---|---|---|---|---|---|---|
| words + meaning | yes | **141** (0.810) | **146** | **143** | **15** | 0.897 | 2.72M / 0.26M |
| words only | yes | 139 (0.799) | 144 | 141 | 20 | 0.902 | 2.96M / 0.24M |
| words + meaning | no | 136 (0.782) | 139 | 140 | 25 | 0.908 | 2.30M / 0.25M |
| words only | no | 134 (0.770) | 135¹ | 141 | 22 | 0.897 | 2.53M / 0.24M |

¹ 8 digits; 6 digits 141. Elsewhere 8 digits equals exact 10.

- **Words + meaning vs words only: +2 samples** in both pairs. That is within sample noise
  (17 of 58 cases don't give the same first code in all 3 samples), so meaning search does
  not hurt and may help slightly. It stays (the architecture's design).
- **WCO notes: +5 samples** for both retrievers, mostly fewer empty answers. Consistent
  across both pairs, still small. They stay for evaluation (licence: §17.2).
- **The largest loss is "no answer" (15–25 samples, about 1 in 10)**: every candidate the
  model names has no declarable TARIC code on the date. Traced case: olive oil →
  `15091020`, a code from before CN 2022, copied from a CN explanatory note that still
  prints it. Empty in most samples too, cause not traced yet: beer in cans, urea,
  LDPE, laundry detergent (words only), office chair. Proposed fix: walk an empty candidate up the code tree in code (8 → 6 → 4 digits), and
  drop or flag passages whose codes no longer exist on the date.
- Wrong codes that repeat: `HOSTALEN CRP100 … PIPE` read as pipe (3917, all rows);
  perlite filter aid as a filter aid (3802) or as unexpanded perlite (2530); jeans as
  non-denim (6204 62 90); sunflower oil "for technical uses" (1512 11 10); EPS
  `BF 395M` often without an answer.
- The set had one wrong code: the USB keyboard was 8471 60 70 ("other"); TARIC says
  keyboards are 8471 60 60, which every sample chose. Fixed in version 2 (scores above).
  A code the model picks unanimously against the set is worth re-checking.
- Cost: about 2.5M input and 0.25M output tokens per row (≈ US$0.4 at $0.10 / $0.50 per
  million). The live runs took about 40 minutes per row.

**Decision:** keep words + meaning and the WCO notes. Next: the empty-answer fix,
measured on this set (the "no answer" column should fall, exact 10 must not).

## HS suggester: no answer when a candidate code is out of date (2026-10-19)

The HS evaluation set (`uv run poe hs-eval`, 58 cases × 3 samples, cases version 2) had
15 (words + meaning) and 20 (words only) samples with no answer. Replaying them showed
three causes. (1) A candidate with no declarable TARIC code on the date: an older CN
code (`15091020`, `340220`, `940130`), an invented one (`84145130`), or a subheading
written as 8 digits (`31021000`, `39011000`). That was 5 / 15 samples. (2) A 10-digit
candidate dropped by the 6-or-8-digit check: 5 / 0. (3) The model ranked none of the
offered codes, or named no candidate: 5 / 5. Stale passages (a CN note still printing
`15091020`, 2018–2020 rulings for `85414090`) were cited in 3 samples of cause 1.

Fix (code decides): a candidate with no declarable code is widened 8 → 6 → 4 digits to
the first level that has some, and the code list tells the model so. A heading's
subheadings are probed like a subheading's CN codes (`reference/completion.py`). A
10-digit candidate is read as its CN code. A line offers at most 30 codes.

claude-haiku-5-5, live, 174 samples per row, before → after:

| Knowledge search | Exact 10 | 6 digits | Top 3 | No answer | Tokens in |
|---|---|---|---|---|---|
| words + meaning | 141 → **156** | 146 → 161 | 143 → 158 | 15 → **2** | 2.72M → 2.81M |
| words only | 139 → **150** | 144 → 156 | 141 → 152 | 20 → **5** | 2.96M → 3.09M |

No case lost an exact sample. The corpus field scores are unchanged.

- Tried and dropped: marking codes that a passage cites but TARIC doesn't know on the
  date, in the passage header. After the fix it changed nothing beyond sampling noise
  (exact 156 → 152 and 150 → 151; no answer 2 → 4 and 5 → 5). The widening already covers
  every stale-passage case.
- Not done: dropping BTI rulings past their `valid_to`. That is 220,440 of the 313,967
  stored rulings on 2026-10-01, and no remaining failure comes from a stale passage. An
  expired ruling for a code that still exists is still good evidence.
- What is left. The probes only see suffixes "00".."90", so they miss CN codes
  like `2203 00 01/09` and `1512 11 91` and two-dash subheadings like `9401 31/39`. Beer
  in cans gets one wrong code and no answer; the office chair is widened to 9401 and still
  misses `9401 39`. The other empty samples are the model naming no candidate (EPS
  `BF 395M`) or ranking none of the offered codes.

**Decision:** keep the widening. Next is wider probing, measured on this set: all
suffixes "01".."99", tried only when the "00".."90" probes find nothing.

## HS suggester: TARIC codes whose endings aren't round (2026-10-19)

To list the declarable codes under a candidate, `reference/completion.py` probes the TARIC
web service with round endings ("00".."90"). That misses CN codes like `2203 00 01/09`
and `1512 11 91/99`, and two-dash subheadings like `9401 31/39`. It also misled the case
set: urea was set to `3102 10 90` as "the only declarable code under 3102 10", but
`3102 10 12` (urea, more than 45 % N) exists. Cases version 3 fixes that case.

Fix (code decides): a 6-digit code that is asked for (a candidate, a widened 8-digit
code, a printed HS6) is probed with every ending, "01".."99": at most 90 more TARIC
calls, once per code, cached like every call. A CN8 code's TARIC subdivisions get every
ending only when the round ones give nothing declarable. Live TARIC calls are capped at
8 at a time.

Tried and dropped: every ending at the heading level too (`9401 31/39`). TARIC describes
the first code under a two-dash or three-dash heading by its parent's text: `9401 31 00`
reads "Swivel seats with variable height adjustment" (not "Of wood"), `4015 12 00`
"Gloves, mittens and mitts", `2203 00 01` "In containers holding 10 litres or less".
Offered with that text, those codes drew the model away from right answers. Over
6 samples, the laundry detergent went from 6 to 4 exact (both searches), the nitrile
gloves from 6 to 4 (words), and the office chair stayed at or below its old score.
Headings keep round endings.

claude-haiku-5-5, live, 174 samples per row, cases version 3 (the "before" row is the
earlier code replayed and scored on version 3), before → after:

| Knowledge search | Exact 10 | 6 digits | Top 3 | No answer | Tokens in |
|---|---|---|---|---|---|
| words + meaning | 153 → **159** | 161 → 163 | 155 → 162 | 2 → **0** | 2.81M → 2.81M |
| words only | 147 → **152** | 156 → 158 | 149 → 154 | 5 → **3** | 3.09M → 3.09M |

Gains: urea 0 → 3 and sunflower oil 0 → 2 (both searches), jeans 2 → 3 (words +
meaning, sampling). No case lost an exact sample. The corpus report is unchanged.

- What is left. Beer in cans now always gets `2203 00 01` ("in containers holding
  10 litres or less" is the parent's text; its own is "in bottles"), never `2203 00 09`
  ("Other"). The office chair still misses `9401 39`. Both need the code's own text and
  its path in the nomenclature, which the web service doesn't give.
- The clean fix is importing the TARIC nomenclature in bulk (a known gap; see
  `reference/completion.py`): children are then listed, not probed, and each code comes
  with its own text and its parents. Not done here.

**Decision:** keep every-ending probes for 6-digit codes and round probes for headings,
until the nomenclature is imported in bulk.

## 2026-10-20: TARIC nomenclature from the published chapter trees

**Change.** Code completion and the HS suggester's code lists no longer probe the TARIC
web service code by code. The TARIC consultation site publishes the whole nomenclature
of a chapter on a date as one file (`nomenclaturetree_en_<YYYYMMDD>_<chapter>_en.js`, two
array literals); `reference/nomenclature.py` reads it as data, and `completion.py` lists a
code's declarable children from it. One download per chapter and date replaces up to
~100 probes; past dates are served (checked for 2010, 2020 and 2024). A code under a
TARIC grouping heading carries that heading in its text.

**What the probes missed.** Codes whose endings aren't round when round ones exist:
- `3904 10 00` had four declarable codes on 2024-03-15 (`…15` and `…25` for aircraft
  granules, `…80` and `…85` for the rest; the web service confirms `3904100015` on that
  date). The probes found only `3904100080` and "completed" the be-pvc lines to it,
  which matched the filed declaration by luck. The line now offers the four (HS-02).
- `3802 90 00` had `…11` and `…19` (diatomaceous earth) besides `…90`.

**Measured** (replay, no live calls; the HS model's answers whose input changed are
missing until re-recorded):

| | Before | After |
|---|---|---|
| Corpus field accuracy | 0.917 | 0.917 |
| Commodity codes exact (corpus) | 9/11 | 6/11 |
| BG415A complete and valid | 6/7 | 3/7 |
| HS evaluation set, answered / exact | 174 / 159 | 74 recorded / 67 |

The corpus drop: both be-pvc packets now show HS-02 (a person picks one of four codes)
instead of a code completed by luck, and tr-expanded-perlite's HS choice call has new
input (the fuller 3802 list) and isn't recorded yet. On the HS set, 100 of 174 answers
need re-recording for the same reason.

**Ranking HS-02 completions.** A printed 6/8-digit code with several declarable
completions now goes to the suggester with the printed code as its only candidate: no
candidates call, the model ranks the completions (at most 3 kept, with TARIC's text and
reasoning) and the first fills the line for checking; the printed code stays its source.

**Re-recorded** (Claude Haiku 5.5, Mistral and OpenAI keys blanked so only HS calls ran):

| | Before (probes) | After (tree + ranking) |
|---|---|---|
| Corpus field accuracy | 0.917 | 0.917 |
| Commodity codes exact (corpus) | 9/11 | 9/11 (be-pvc: `3904100080` ranked first, for checking) |
| BG415A complete and valid | 6/7 | 6/7 |
| HS set exact 10 / 6 digits / top 3 | 159 / 163 / 162 of 174 | 156 / 161 / 162 of 174 |

- **Urea (case set v4).** The case expected `3102 10 12`, set from the web service, which
  shows that code with its group heading ("urea containing more than 45 % N"). Its own line
  is "in aqueous solution, 31,8-33,2 % urea"; granular 46 % N urea is `3102 10 19`
  ("Other" under the same heading). The case now expects `3102 10 19` (verify with a
  broker), so the old 3/3 were not right answers: counted fairly, before was 156 too. The
  model now answers `3102 10 90` (urea not over 45 % N): still a miss.
- **Gains** the tree was expected to bring: beer in cans gets `2203 00 09`/`01` from their
  own texts (3/3), and the office chair reaches `9401 39` (2/3; never before).
- **Losses:** sunflower oil 2 -> 1 (sampling), urea as above.

**Decision:** switch to the chapter trees and HS-02 ranking (merged 2026-10-20).

## `extract_invoice.v3`: one code printed for all the goods (2026-10-19)

The Mexico invoice prints `HS Code: 39031100` once, below its five rows. Strict models
(Claude Haiku 5.5, gpt-5.5) left the rows without a code; mistral-large copied it.
v3 tells the model to put such a code on every goods row, citing the line it is printed on.

A header field (`commodity_code`, or a list) was tried first and refused by Anthropic:
the invoice schema is at the size limit of its structured-output grammar ("The compiled
grammar is too large"). So v3 changes only the prompt; see `extract/schemas/invoice.py`.

| Extract | Fields | Commodity codes exact | BG415A complete |
|---|---|---|---|
| claude-haiku-5-5, v2 (+ HS suggester) | 0.862 | – | – |
| claude-haiku-5-5, v3 (+ HS suggester) | 0.862 | **10/11** | 4/7 |
| mistral-large, v2 (+ HS suggester, current) | **0.917** | **10/11** | **6/7** |

Haiku's remaining gap is the Mexico packing list ("16 SS6": a supplier's own package code,
read as a quantity; no global mapping by design) and three single fields.

**Not merged yet:** mistral-large has no v3 recordings, so the corpus gate can't score v3
on the decided models until Mistral credits return. Then: `uv run poe corpus-record`,
compare with the v2 baseline, and merge.

## 2026-10-20: extract_invoice.v3 recorded with Mistral Large

v3 joins two changes: a code printed once for all the goods goes on every row (above),
and the exporter's origin statement plus the invoice's own number and date (an origin
declaration, N864, for the duty estimate, ORG-02 and DOC-02). Recorded with the decided
models (segment mistral-medium, extract mistral-large; OpenAI blanked).

| | v2 | v3 |
|---|---|---|
| Corpus field accuracy | 0.917 | 0.917 |
| Commodity codes exact | 9/11 | 9/11 |
| BG415A complete and valid | 6/7 | 6/7 |
| Synthetic field accuracy / BG415A | 0.996 / 19 of 20 | 0.996 / 19 of 20 |

No development invoice prints an origin statement, so that part is covered by unit
tests only. **Decision:** switch to v3 (merged 2026-10-20). The schema is now over
Anthropic's grammar limit (`extract/schemas/invoice.py`).

## 2026-10-20: extract_key_fields.v2, commodity codes on supporting documents

v2 lists a supporting document's goods entries when one prints an origin or a commodity
code, with that code. A matched entry's code fills an invoice line that prints none;
precedence group `commodity_code` is `fill_only`, so it never contests a printed code.
Recorded with the decided models (mistral-medium / mistral-large; OpenAI blanked).

| | v1 | v2 |
|---|---|---|
| Corpus field accuracy | 0.917 | 0.917 |
| Commodity codes exact / 6 digits | 9/11 / 10/11 | **10/11 / 11/11** |
| BG415A complete and valid | 6/7 | 6/7 |
| Synthetic field accuracy / BG415A | 0.996 / 19 of 20 | 0.996 / 19 of 20 |

de-hdpe: the invoice prints no code; the Turkish T1's item prints 39012090 for the same
goods, completed to `3901209000` (the filed code) instead of the suggester's plastic
pipe (3917). **Decision:** switch to v2 (merged 2026-10-20).

## 2026-10-28: Claude 5.5 models as the extract model

The user's question: production pays the tokens, so which extract model is most accurate?
Claude couldn't extract invoices until now: the invoice schema (`extract_invoice.v3`) is
over Anthropic's structured-output grammar limit, and Settings refused an Anthropic extract
model.

**Adapter change (one path for every schema).** The Anthropic adapter no longer asks for a
grammar. The JSON schema goes into the system prompt and the reply is one JSON object
(`llm/anthropic.py`); the client validates every answer, as before, and now asks once more
with the same request when an answer doesn't validate (`llm/client.py`, all providers; a
second invalid answer is still an error and nothing invalid is cached). The Settings
validator is gone. Two other ways were tried on the corpus first and dropped:

- **A non-strict tool call** (`tools` with the schema, `tool_choice: auto`, because a forced
  tool is a 400 on Opus 5.5 and Sonnet 5.5). Haiku 5.5 and Opus 5.5 wrapped the answer in an
  extra `{"input": …}` object (fixed by rewording), and Sonnet 5.5 leaked tool-call markup
  (`<parameter name="value">`) into nullable object fields, the same output on the retry:
  9 of its supporting-document answers failed validation twice.
- **Slimming the schema** would change what the app reads for every provider; not needed.

**Setup.** The 7 development packets, page reading with Claude Haiku 5.5 (`--ocr
anthropic:claude-haiku-5-5`, as chosen in ocr-comparison-m1.md), segmentation replayed from
Mistral Medium recordings for every row, services and HS on Haiku 5.5 (replayed). Mistral
Large is the recorded run `ocr-haiku55-mistral` (replay only). Command per row:
`uv run poe corpus --live --ocr anthropic:claude-haiku-5-5 --extract <model> --tag <tag>`.
Default effort (Opus and Haiku `medium`, Sonnet `high`). Mistral and OpenAI keys blanked
during the live runs: no Mistral call was made. Expected values are drafts.

| Extract | Fields | Doc types | Findings precision (forbidden / raised) · recall | BG415A complete | Codes exact | Extract cost per packet | Latency per call | Wall per packet |
|---|---|---|---|---|---|---|---|---|
| mistral-large (decided) | **0.910** (132/145) | 0.835 | 0.967 (1/30) · 1.000 | **6/7** | 11/11 | $0.013 | ≈6 s¹ | – |
| claude-haiku-5-5 | 0.883 (128/145) | 0.835 | 0.923 (2/26) · 1.000 | 5/7 | 11/11 | **$0.007** | 5.1 s | 10.1 s |
| claude-sonnet-5-5 | 0.862 (125/145) | 0.835 | 0.923 (2/26) · 1.000 | 3/7 | 11/11 | $0.092 | **3.1 s** | **8.2 s** |
| claude-opus-5-5 | 0.883 (128/145) | 0.835 | **1.000** (0/22) · 1.000 | 5/7 | 11/11 | $0.221 | 6.0 s | 11.7 s |

¹ From the 2026-10-27 live run, averaged with the Mistral Medium segment calls in it.
Cost: tokens of the extract role × list prices (Haiku $0.10/$0.50, Sonnet $2/$10, Opus
$4/$20, Mistral Large $0.50/$1.50 per million in/out). Claude reads about twice the input
tokens (the schema is in the prompt, and another tokenizer). "Wall per packet" is the whole
packet with only the extract calls live.

**Synthetic packets** (20, verified expectations; same setup, `poe corpus-synthetic`):

| Extract | Fields | Doc types | Findings precision · recall | BG415A complete |
|---|---|---|---|---|
| mistral-large | 0.994 (474/477) | 0.987 | 1.000 (0/103) · 1.000 | 19/20 |
| claude-haiku-5-5 | 0.994 (474/477) | 0.987 | 1.000 (0/87) · 1.000 | 19/20 |
| claude-opus-5-5 | **0.998** (476/477) | 0.987 | 1.000 (0/83) · 1.000 | 19/20 |

`syn-scan-cmr`'s CMR is unread in all three rows (its segment call isn't recorded and
Mistral's budget is exhausted), so that packet scores 0.958 everywhere. Opus gets the
`syn-turkish` row package counts (+2); Haiku gets those and loses the same two on
`syn-packages-disagree`.

**Per field, development corpus** (against Mistral Large):

- `mx-expandable-polystyrene-sea-2023`, **−5 for every Claude model.** The packing lists
  print `16 SS6` (a supplier's own code for super sacks). Claude reports it as quantity 16
  with unit `SS6`; Mistral reports it as a package count with kind `SS6`. A quantity in an
  unknown unit doesn't become a package count, so five row counts and the header count stay
  empty. Claude follows "values exactly as printed" and doesn't guess what `SS6` is.
- `tr-expanded-perlite-road-2024`, **−1 for every Claude model.** The invoice prints
  `Exworks`; the schema says "Three-letter Incoterm only, e.g. FCA", so Claude returns null
  and Mistral returns `Exworks` (which the code maps to EXW).
- `de-hdpe-granules-road-2024`, **+2 for Haiku and Opus.** They report the packing list and
  CMR count as `935` (Mistral as `935 BAGS`, which the count normaliser drops, so the bill of
  lading's 990 won). Opus also removes a forbidden MASS-01. Sonnet reads 17 instead.
- Sonnet only: the invoice currency (printed `USD` once, `$` at the amounts) is missed on
  two packets (−2), and one more line misses its gross mass.

So the totals differ by 4 fields of 145, and 6 of those fields come from two instructions
that Claude follows to the letter (the M1 pattern again: "never infer" rewards the model
that bends it). Both are data fixes, not model choices: the incoterm description should
accept a printed name, and the packing-list prompt should say that a count next to a
package code is the package count. With them, Opus and Haiku would be about level with
Mistral Large, not clearly ahead.

**Full Claude** (segment too; extract Opus 5.5), to check that a Mistral outage isn't fatal:

| Segment | Fields | Doc types | Findings precision | BG415A |
|---|---|---|---|---|
| mistral-medium (replayed) | 0.883 | 0.835 | 1.000 (0/22) | 5/7 |
| claude-haiku-5-5 | 0.883 | 0.812 | 0.926 (2/27) | 4/7 |
| claude-sonnet-5-5 | 0.883 | 0.812 | 1.000 (0/23) | 5/7 |

The field score doesn't move; segmentation loses 2 of 85 documents (the 10-page A.TR file
split into 10, a temporary-storage document typed as a transport order; Haiku also types
the e-FATURA as a commercial invoice, which raises MASS-01/02). Sonnet 5.5 segments for
$0.08 per packet at 1.8 s per call. A full-Claude setup (Sonnet segment, Opus or Haiku
extract, Haiku pages) is viable: a few points below the decided pair on this corpus, no
lost goods lines.

**Spend:** about $10 of Anthropic tokens over all runs, including two discarded rounds
(the tool-call attempts), the synthetic and full-Claude rows. No Mistral or OpenAI tokens:
the one Mistral call attempted (the `syn-scan-cmr` segment call) was refused, budget exhausted.

**Decision: the extract model stays `mistral:mistral-large-latest`.** No Claude model is
clearly more accurate: on the development corpus every one is 4–7 fields behind, for
reasons that are instructions rather than reading; on the synthetic set Opus is 2 fields
ahead (one packet). Claude can now extract invoices, so `DOCUAI_EXTRACT_MODEL=
anthropic:claude-opus-5-5` is a working alternative (for example while Mistral's quota is
paused until 2026-11-01). Among the Claude models, Opus 5.5 is the most accurate (no
forbidden finding, best synthetic score); Haiku 5.5 matches its field score at 1/30 of the
cost; Sonnet 5.5 is last. Next: the two data fixes above, then compare Opus and Mistral
Large again (that needs Mistral re-recordings, so after the quota returns).
