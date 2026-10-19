# Service invoices: customs value, VAT base or neither (2026-10-19)

Status: decided for the prototype. Every treatment is rule data to **verify with a broker**
(docs/open-inputs.md).

## Problem

A packet often holds invoices for services around the shipment: road or sea freight,
port and terminal charges at arrival, container cleaning, delivery-order fees, storage,
trucking to the importer's warehouse, customs agency fees. Until now every such invoice
was typed `freight_invoice`, read by `extract_key_fields.v1` (one amount and a currency),
and when the Incoterm left freight out of the price (EXW, FCA, FAS, FOB) its whole amount
was added to the customs value by gross mass. Port charges after arrival inflated the
customs value, and there was no VAT base at all.

## The law, in short

- **Customs value** (UCC Art. 70, 71(1)(e), 72(a)): transport, loading, handling and
  insurance costs *up to the place where the goods enter the Union* are added when the
  price doesn't include them; transport costs *after* that place are not part of it.
  When the same carriage runs past the place of entry, Art. 138 of Implementing
  Regulation 2015/2447 allows the cost to be split by distance.
- **Import VAT base** (VAT Directive Art. 85, 86(1)(b); Bulgarian VAT Act Art. 55): the
  customs value, plus duties and other charges due because of the import, plus incidental
  costs (commission, packing, transport, insurance) up to the first place of destination.
  Bulgarian VAT Act Art. 30 exempts (0 %) services related to the import *whose value is
  in that base*; a service charged with 20 % Bulgarian VAT is a domestic supply and is not
  added again.

## What the filed declarations show

| Packet | Service invoice | Filed treatment |
|---|---|---|
| tr-soap-noodles-sea-2020 (CIF Varna) | carrier agent's Varna charges, 0 % VAT (Art. 30), BGN 479.18 | 4/9 code BC; customs value 33 442.26 unchanged; **VAT base 33 921.44 = customs value + 479.18** (VAT paid 6 784.29 = 20 %) |
| same | trucking Varna → Devnya, 20 % VAT, BGN 234.70 | nowhere |
| be-pvc-granules ×3, tr-perlite-filter-aid (FCA/EXW, road from Turkey) | forwarder's whole-route freight to Haskovo / Varna-West, 0 % VAT | AK, the whole amount, in the customs value |
| mx-expandable-polystyrene-sea-2023 (CIF Varna) | Varna port charges 0 % VAT; on-carriage 20 % VAT | VAT base = customs value + duty only (open question) |
| cn-phosphoric-acid-sea-2020 (CIF, holdout) | Varna charges 0 % VAT; haulage with VAT | BC 803.06 for the Varna charges |

## Decision

**Perception (LLM).** A new extractor `extract_services.v1` (rule 6: a new version, the
old path for this type deleted) reads each service line as printed: description, amount
and currency, where it starts and ends (or where it was done), and the invoice's VAT
rate, all cited. The model also names, from a fixed list in the schema, the *kind* of
service (transport, insurance, handling, storage, inspection, documentation, forwarding,
customs_clearance, duties_taxes, other) and the ISO country of each place. These are
readings, stored as the normalised value next to the printed text; no keyword matching
on document text anywhere. The schema has 12 nullable fields, within Anthropic's
structured-output limits.

**Decision (code, rule data).** `draft/services.yaml` maps each kind to a basis:

- *route* (transport): outside → outside is before entry; inside → inside is after
  entry; outside → inside **crosses the entry point**;
- *place* (handling, storage, inspection, documentation, forwarding): a place in a member
  state is after entry, elsewhere before;
- *fixed*: customs agency fees → VAT base; duties and taxes paid on the buyer's behalf,
  and anything else → neither (the duty is counted once, from the estimate).

A country printed with the place wins over the model's reading. Then `draft/value.py`:

| Where | Treatment |
|---|---|
| before entry, Incoterm leaves the cost out | customs value (AK; freight by gross mass, insurance by value) |
| before entry, Incoterm includes it | neither (already in the price) |
| crosses entry | customs value, **whole amount**, check `SVC-01` (the split can't be decided: the packet doesn't say where the border is on the route, or the distances) |
| place unknown | customs value as before (today's behaviour), check `SVC-02`; but if the invoice charges VAT, it is a domestic supply: after entry |
| after entry, 0 % / no VAT | VAT base only |
| after entry, VAT charged | neither |

A service invoice with a total but no service lines is one carriage of unknown route
(today's behaviour, with `SVC-02`). A line without a currency takes the document's.

**Projection.** `draft/vat.py` adds the indicative VAT base to the draft: the lines'
customs values + the duty estimate + the after-entry service costs, each part keeping its
lineage (`Valuation.services[*].observation_ids`). The UI shows it on the Values tile and
in the inspector (DESIGN.md, ValueLedger), with every service line and where it went.
MISV computes the real VAT; the BG415A XML is unchanged (writing BC is an open input).

**Model.** Service invoices have their own pipeline role, `DOCUAI_SERVICES_MODEL`,
provisionally `anthropic:claude-haiku-5-5`: the extract role's Mistral had no credits, so
the new prompt could only be recorded with Haiku (Mistral and OpenAI blocked during the
run). It is compared with the extract model once credits return.

**Limits.** The place of entry itself is not extracted from the transport documents
(CMR, B/L): the transport extractor runs on Mistral and couldn't be re-recorded. With it,
a carriage ending at the port of entry (sea freight to Varna) would not raise SVC-01.

## Corpus (replay, development packets)

| | Before | After |
|---|---|---|
| Field accuracy | 0.917 | 0.917 |
| Document type accuracy | 0.859 | 0.859 |
| Findings precision (forbidden raised) | 0.846 (2 of 13) | 0.882 (2 of 17) |
| Findings recall | 1.000 | 1.000 |
| Commodity codes exact | 9/11 | 9/11 |
| BG415A complete and valid | 6/7 | 6/7 |

The new findings are SVC-01 on the three road packets whose freight runs from Turkey into
Bulgaria (be-pvc-granules-no-cmr, be-pvc-granules-road, tr-perlite-filter-aid), the
case the broker notes flag. tr-soap-noodles-sea-2020 now gives a VAT base of customs value
+ the 0 %-VAT Varna charges, without the 20 %-VAT trucking, as the filed declaration did;
tr-perlite-filter-aid's freight (printed with "лв." only in the amount in words) is now
read in BGN instead of the goods invoice's USD.
