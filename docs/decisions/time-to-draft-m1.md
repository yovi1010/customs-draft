# Drop-to-draft time, M1 (2026-10-17)

**Target** (ARCHITECTURE.md §2): a usable draft for a typical 4–6 document packet in under 60 s.

**Measured** with `uv run poe corpus --fresh`: the production pipeline on the 7 development
packets, with an empty recorder, so every OCR and LLM call is real (Mistral OCR,
mistral-medium segmentation, mistral-large extraction), on this machine.

| Packet | Documents | Seconds |
|---|---|---|
| be-pvc-granules-no-cmr-road-2024 | 10 | 17.7 |
| be-pvc-granules-road-2024 | 9 | 22.8 |
| de-hdpe-granules-road-2024 | 14 | 24.9 |
| mx-expandable-polystyrene-sea-2023 | 18 | 24.4 |
| tr-expanded-perlite-road-2024 | 10 | 12.8 |
| tr-perlite-filter-aid-road-2020 | 10 | 18.0 |
| tr-soap-noodles-sea-2020 | 14 | 21.3 |

All under 25 s, with 9–18 documents per packet, so the target holds with room to spare.
Files are processed in parallel and a file's documents one after another; the slowest file
sets the time. A repeat of the same packet makes no provider call (the stage cache).

Not measured here: the 2 s "something visible" target, which is the UI (the drop opens the
workspace at once), and queue wait in the worker.
