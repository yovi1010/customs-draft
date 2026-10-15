# cn-phosphoric-acid-sea-2020

Source folder: `Other/SET_8` (`2X20 PHOSPHORIC ACID-CN-02.10.2020`, including its `MSDS` subfolder; the `.rar` archives were ignored).

Holdout: do not look at this packet while tuning prompts or rules; score it only at the end of a milestone.

## Shipment

52.9 t of phosphoric acid 85% food grade (IMO class 8, UN 1805) from a Chinese producer to a Bulgarian importer, sea freight in two 20' containers (MOAU0716781, TCLU3919695). Loaded at Qinzhou on the ONE vessel KOTA RANCAK 0220S; the B/L names Istanbul as port of discharge and Varna as place of delivery, and the goods reached Varna on the feeder TOMRIZ A V.0039 (manifest BG002002/37152U8 of 30.09.2020). Incoterm CIF Varna, invoice in USD (41,859.00). The invoice has two goods rows with the same description, split by packaging: 13.3 t in 380 drums of 35 kg (USD 810/t) and 39.6 t in 24 IBCs of 1,650 kg (USD 785/t). The broker filed one declaration item (CN 2809200010, origin CN, erga omnes duty 5.5%, 404 packages, kind PC).

## What this packet tests

- Sea shipment with a B/L, two containers and a transhipment (B/L port of discharge Istanbul ≠ place of delivery Varna; the arriving vessel differs from the B/L vessel).
- Two invoice rows with identical descriptions that must be told apart by quantity and packaging (lines are matched by `row`).
- Quantities in metric tons (`MT`) on the invoice, with masses in kg on the packing list.
- Mixed packaging (drums and IBCs) that the declaration collapses into one package kind.
- Chinese official certificates (health certificate, certificate of quality) with an attachment page, and a certificate of origin marked "issued retrospectively".
- A 10-page safety data sheet that carries no declaration data (noise).
- Bulgarian-language forwarder invoices (terminal charges and inland haulage) and an arrival notice.
- Every mass and count agrees across documents, so most rules must stay quiet.

## Files

| Original filename | New filename | Role |
|---|---|---|
| COMMERCIAL INVOICE.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| PACKING LIST.pdf | files/02-packing-list.pdf | input: packing_list |
| BILL OF LADING.pdf | files/03-bill-of-lading.pdf | input: bill_of_lading (2 pages) |
| CERTIFICATE OF ORIGIN.pdf | files/04-certificate-of-origin.pdf | input: certificate_of_origin (CCPIT, non-preferential) |
| HEALTH CERTIFICATE.pdf | files/05-health-certificate.pdf | input: health_certificate (page 2 = attachment) |
| CERTIFICATE OF QUALITY.pdf | files/06-quality-certificate.pdf | input: quality_certificate (page 2 = attachment) |
| CERTIFICATE OF ANALYSIS.pdf | files/07-certificate-of-analysis.pdf | input: certificate_of_analysis |
| INSURANCE.pdf | files/08-insurance.pdf | input: insurance (PICC policy, USD 46,044.90 insured) |
| NOA-TOMRIZ A-V.0039-580-1783-BGVAR-20200929-28-[FWD].pdf | files/09-arrival-notice.pdf | input: arrival_notice |
| 5000046644-A00202-[FWD]-ZHOA17288400.pdf | files/10-freight-invoice.pdf | input: freight_invoice (Varna terminal/documentation/cleaning charges, BGN 803.06) |
| 5000046645-A00202-[FWD]-ZHOA17288400.pdf | files/11-freight-invoice.pdf | input: freight_invoice (haulage Varna to Devnya, BGN 664.98 + VAT) |
| НАРЕЖДАНЕ ЗА ЕКСПЕДИЦИЯ.pdf | files/12-delivery-order.pdf | input: delivery_order |
| MSDS/85% MSDS 欧版.pdf | files/13-safety-data-sheet.pdf | input: safety_data_sheet |
| 0 20BG002002037323R3.pdf | reference/01-filed-declaration.pdf | reference: accepted H1 declaration, MRN 20BG002002037323R3 |
| 0 200000131177940H000478.pdf | reference/02-lodged-declaration.pdf | reference: same declaration as lodged (LRN), before acceptance |
| 0 ДЕКЛАРАЦИЯ СТОЙНОСТ.pdf | reference/03-value-declaration.pdf | reference: DV1 value declaration prepared by the broker |
| 0 ИЗЧИСЛЯВАНЕ НА НАЛОЗИ.pdf | reference/04-duty-calculation.pdf | reference: TARIC duty calculation |
| 0 МАНИФЕСТ TOMRIZ A.pdf | reference/05-manifest-lookup.pdf | reference: port-of-Varna manifest lookup (broker helper) |
| МИТО.pdf | reference/06-duty-payment.pdf | reference: duty payment order |
| [forwarder name].pdf | reference/07-freight-payment.pdf | reference: payment of the two forwarder invoices |
| TTL_HAU_TRANSPORT_ORDER20-MOAU0716784.pdf | reference/08-haulage-order-moau0716781.pdf | reference: haulage order filled in by the broker/forwarder |
| TTL_HAU_TRANSPORT_ORDER20-TCLU3919695.pdf | reference/09-haulage-order-tclu3919695.pdf | reference: haulage order filled in by the broker/forwarder |
| Uvedomitelno pismo.pdf | reference/10-authorisation-letter.pdf | reference: importer's letter nominating its representative (broker paperwork) |

## Values I was unsure about

- **declaration_date** 2020-10-02 is the date on the accepted declaration (MRN version). The lodged version prints 01.10.2020 and the duty calculation uses 30.09.2020.
- **packages_kind** "PC" is what the broker filed (6/9 "PC Колет") for 404 packages. In fact the packages are drums and IBCs, so DR/IB would be more precise. A broker should confirm whether PC is the expected answer.
- **Package split.** The packing list and certificates say 380 drums + 24 IBCs. The B/L and delivery order say 388 drums in one container and 16 IBCs in the other. The total is 404 everywhere, so PKG-01 is in `must_not`, but the per-kind split disagrees. (The filed description reads 380 drums + 8 IBCs in MOAU and 16 IBCs in TCLU, which is consistent with both readings.)
- **Line units.** The invoice states 13.3MT and 39.6MT, so I used TNE. An extractor that normalises to KGM (13300 / 39600) would be equally right; a broker should decide which unit the scorer expects.
- **Line gross masses** (13870, 40968) come from the packing list and the certificate of origin. The B/L gross masses are per container (27526 / 27312), not per line.
- **Customs value additions.** The declaration lists code BC with BGN 803.06 (= freight invoice 5000046644, local Varna charges), but the customs value equals the invoice value converted at 1.67279 (70021.32), and the DV1 shows 803.06 as a deduction (box 21) without subtracting it from the total. No `header` field covers this, so it is not in expected.json.
- **INC-01** is in `must_not` because the Incoterm is CIF (freight and insurance included), and an insurance policy is in the packet.
- **ORG-02** is in `must_not`: the filed preference is 100 (erga omnes), and no preference is claimed.
- **The delivery order** (files/12) carries a handwritten MRN fragment ("37323R3") added after clearance. It is still treated as an input, since the broker receives it before filing, but this is a small leak of the answer.
- **Health certificate / DOC-02.** The duty calculation shows measure 755 (waste-shipment, CD572–CD577) with a "check" warning, which a waste-shipment rule would not consider satisfied by a health certificate. I left DOC-02 out of both lists.

Anonymised: no. Status: draft, not verified by a broker.
