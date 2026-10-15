# mx-expandable-polystyrene-sea-2023

Source folder: `Other/SET_7` (`2X20 EPS-MX-J-26.04.2023`, including its `STORAGE` subfolder; the duplicate archives `SET_7.rar` and `SET_7_declarations.rar` were ignored).

## Shipment

Two 20' open-top containers (MSCU2562488, TRIU0234228) of expandable polystyrene (EPS, IMO class 9, UN2211). The goods are 40 super sacks of 800 kg: 32 000 kg net / 32 520 kg gross. They were shipped by sea from Altamira (MX) to Varna (BG) under an MSC sea waybill. The Mexican producer shipped them; a German trader invoiced them in USD. Incoterm CIF Varna (Incoterms 2010). The invoice has 5 lines (grades BF295, BF395M, BF395, BF395S, BF495, all at USD 1 570/t, total USD 50 240.00). The goods were declared on 26.04.2023 as an **H2 customs-warehousing declaration** (procedure 7100) into the importer's private customs warehouse, not as a release for free circulation. The duty shown (6.5 %, erga omnes, 4/17 = 100) is calculated but not payable. No preference was claimed, although the packing lists and certificates of analysis carry an approved-exporter statement of Mexican preferential origin.

## What this packet is good for testing

- Two containers with separate packing lists. Each packing list mixes grades, and BF395M is split across two lots on one packing list.
- Invoice by a third-country intermediary (DE) while the origin and dispatch country is MX.
- Origin declaration printed on the packing lists (and the certificates of analysis), not on the invoice.
- Sea waybill with a rider page holding the per-container details.
- Quantity in metric tonnes (`MT` → `TNE`), net mass in kg.
- Matching ambiguity: `BF395` is a substring of `BF395M` and `BF395S`, so line 3 is matched by `row`.
- H2 warehousing declaration rather than H1; storage costs after clearance (STORAGE folder).

## Files

| Original filename | New filename | Role |
|---|---|---|
| COMMERCIAL INVOICE.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice (page 2 empty letterhead) |
| PACKING LIST-MSCU2562488.pdf | files/02-packing-list.pdf | input: packing_list + origin_declaration |
| PACKING LIST-TRIU0234228.pdf | files/03-packing-list.pdf | input: packing_list + origin_declaration |
| BLMEDUX5280326.pdf | files/04-sea-waybill.pdf | input: sea_waybill (3 pages incl. rider and terms) |
| 1.CERTIFICATE OF ANALYSIS-BF295.pdf | files/05-certificate-of-analysis.pdf | input: certificate_of_analysis |
| 2.CERTIFICATE OF ANALYSIS-BF395M.pdf | files/06-certificate-of-analysis.pdf | input: certificate_of_analysis (2 lots, 2 pages) |
| 3.CERTIFICATE OF ANALYSIS-BF395.pdf | files/07-certificate-of-analysis.pdf | input: certificate_of_analysis |
| 4.CERTIFICATE OF ANALYSIS-BF395S.pdf | files/08-certificate-of-analysis.pdf | input: certificate_of_analysis |
| 5.CERTIFICATE OF ANALYSIS-BF495.pdf | files/09-certificate-of-analysis.pdf | input: certificate_of_analysis |
| INSURANCE.pdf | files/10-insurance.pdf | input: insurance (producer's cover, USD 49 600) |
| NOA MEDUX5280326.pdf | files/11-arrival-notice.pdf | input: arrival_notice |
| a2023-7100050517VAT.pdf | files/12-freight-invoice.pdf | input: freight_invoice (local charges; listed on the declaration as N380) |
| a2023-7100050518VAT.pdf | files/13-freight-invoice.pdf | input: freight_invoice (on-carriage to warehouse) |
| МАНИФЕСТ MSC IZMIR F.pdf | files/14-cargo-manifest.pdf | input: cargo_manifest (port web page with manifest no. 93438U7) |
| Заявка за автоконтейнеровоз Варна-MEDUX5280326.pdf | files/15-transport-order.pdf | input: transport_order |
| STORAGE/a2023-7100050635VAT.pdf | files/16-storage-invoice.pdf | input: other (storage charges) |
| 0 23BG002002093502R1.pdf | reference/01-filed-declaration.pdf | reference: released H2 declaration (MRN) |
| 0 230000131177940H001139.pdf | reference/02-declaration-submitted.pdf | reference: same declaration at "submitted" status, under its LRN |
| 0. I.ИЗЧИСЛЯВАНЕ НА НАЛОЗИ-BF295.pdf | reference/03-duty-calculation-bf295.pdf | reference: duty calculation |
| 0 II.ИЗЧИСЛЯВАНЕ НА НАЛОЗИ-BF395M.pdf | reference/04-duty-calculation-bf395m.pdf | reference: duty calculation |
| 0 III.ИЗЧИСЛЯВАНЕ НА НАЛОЗИ-BF395.pdf | reference/05-duty-calculation-bf395.pdf | reference: duty calculation |
| 0 IV.ИЗЧИСЛЯВАНЕ НА НАЛОЗИ-BF395S.pdf | reference/06-duty-calculation-bf395s.pdf | reference: duty calculation |
| 0 V.ИЗЧИСЛЯВАНЕ НА НАЛОЗИ-BF495.pdf | reference/07-duty-calculation-bf495.pdf | reference: duty calculation |
| UVEDOMITELNO PISMO-MEDUX5280326.pdf | reference/08-notification-letter.pdf | reference: broker's nomination letter to the carrier agent |
| НАРЕЖДАНЕ ЗА ЕКСПЕДИЦИЯ-MSCU2565488.pdf | reference/09-expedition-order-mscu2562488.pdf | reference: container release order with the declaration number written on it by customs |
| НАРЕЖДАНЕ ЗА ЕКСПЕДИЦИЯ-TRIU0234228.pdf | reference/10-expedition-order-triu0234228.pdf | reference: same, second container |
| STORAGE/ЕМ ЕС СИ.pdf | reference/11-storage-payment.pdf | reference: bank payment advice for carrier invoices (storage etc.), post-clearance, no declaration data |

The original expedition-order filename says MSCU2565488, but the container is MSCU2562488 on every document.

## Values I was unsure about

- **Declaration type.** The filed declaration is H2 (customs warehousing, procedure 71), not H1. The header still has `declaration_type` `IM` and `additional_declaration_type` `A`. The schema has no field for the procedure or the data set.
- **invoice_total and incoterm.** The H2 declaration leaves 4/11 and 4/1 empty, so these come from the invoice (USD 50 240.00, CIF Varna).
- **packages_kind.** I used `JB`: the B/L says "SACKS / SUPER SACK 800", the packing lists say "SS6" and the expedition orders say "ТОРБИ" (bags). The filed declaration used `PC` per item.
- **Line 3 (BF395)** is matched by `row: 3` because `description_contains: "BF395"` would also match BF395M and BF395S.
- **Unit.** The invoice gives quantities in `MT` (metric tonnes), recorded as `TNE` with `12.8` etc. The declaration has no supplementary unit.
- **Preference.** A Mexican preferential-origin statement exists, but the broker declared erga omnes (100). So ORG-02 must not fire (no preference claimed, and a proof exists anyway). Whether the draft should suggest the EU-Mexico preference is a broker question.
- **Insurance** covers USD 49 600 on the producer's invoices F111527/F111528, which differ from the trader's invoice. This is not used for any expected value.

Anonymised: no. Status: draft, not verified by a broker.
