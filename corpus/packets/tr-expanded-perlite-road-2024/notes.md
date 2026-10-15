# tr-expanded-perlite-road-2024

Source folder: `Other/SET_9` (`500 КГ EXPANDED PERLITE-TR-04.12.2024`; the `.rar` archives were ignored).

## Shipment

500 kg of expanded perlite (M-300, micronized) on one pallet, from a Turkish producer in Istanbul to a Bulgarian importer. The goods travelled as part of a groupage truck (X6359BC / X9691EE), under a Turkish export declaration and a T1 transit (24TR341300013628L7) from Muratbey customs, Istanbul, to Varna-Zapad (BG002002). At Varna they were first placed in temporary storage, then released for free circulation. Incoterm EXW Istanbul, invoice in EUR (315.00), one invoice line. The forwarder's invoice (EUR 280.00 = BGN 547.63, Istanbul to Devnya) was added in full to the customs value as addition AK. An A.TR claims the customs-union preference (code 400, duty 0%). CN 6806209000.

## What this packet tests

- EXW with a separate freight invoice that has to be added to the customs value (INC-01 must not fire, because a freight amount is present).
- A.TR movement certificate plus a Turkish chamber certificate of origin.
- Turkish export declaration and NCTS T1 transit accompanying document as inputs (Turkish-language forms).
- Single line, single pallet, a small consignment; the CMR, packing list, invoice, A.TR and transit all agree on 540 kg gross.
- Package kind wording differs per document: "1 Pallet" (packing list), "1 CAPS" (CMR), "1/BI" (transit item list), "PX" as filed.
- Noise documents: quality certificate, 3-page MSDS.

## Files

| Original filename | New filename | Role |
|---|---|---|
| COMMERCIAL INVOICE.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| PACKING LIST.pdf | files/02-packing-list.pdf | input: packing_list |
| CMR.pdf | files/03-cmr.pdf | input: cmr |
| A.TR.pdf | files/04-atr.pdf | input: atr |
| CERTIFICATE OF ORIGIN.pdf | files/05-certificate-of-origin.pdf | input: certificate_of_origin |
| EXPORT.pdf | files/06-export-declaration.pdf | input: export_declaration (Turkish) |
| ТРАНЗИТ.pdf | files/07-transit-declaration.pdf | input: transit_declaration (T1 TAD + item list) |
| [forwarder]_TR_.pdf | files/08-freight-invoice.pdf | input: freight_invoice |
| QUALITY CERTIFICATE.pdf | files/09-quality-certificate.pdf | input: quality_certificate |
| MSDS.pdf | files/10-safety-data-sheet.pdf | input: safety_data_sheet |
| 0 24BG002002129960R1.pdf | reference/01-filed-declaration.pdf | reference: accepted H1 declaration, MRN 24BG002002129960R1 |
| 0 240000131177940H030791.pdf | reference/02-lodged-declaration.pdf | reference: same H1 declaration as lodged (LRN) |
| 0 24BG002002129958U4.pdf | reference/03-temporary-storage-declaration.pdf | reference: accepted G4 temporary storage declaration |
| 0 240000131177940W030793.pdf | reference/04-lodged-temporary-storage-declaration.pdf | reference: same G4 as lodged (LRN) |
| ДВС.pdf | reference/05-temporary-storage-form.pdf | reference: ДВС (temporary storage) form, signed |
| 0 ДВС.xlsx | reference/06-temporary-storage-form.xlsx | reference: ДВС form source spreadsheet |
| ИЗЧИСЛЯВАНЕ НА НАЛОЗИ.pdf | reference/07-duty-calculation.pdf | reference: TARIC duty calculation |
| СТАВКА МИТО.pdf | reference/08-duty-rate.pdf | reference: TARIC duty rate printout |

## Values I was unsure about

- **declaration_date** 2024-12-04 is the acceptance date of the H1 (04.12.2024 11:07:22).
- **incoterm_place** "ISTANBUL" is the place on the filed declaration and the Turkish export declaration. The invoice only says "Exworks" without a place.
- **packages_kind** "PX" as filed. The CMR says "1 CAPS" and the transit item list "BI", so an extractor reading only the CMR could disagree.
- **Line unit** KGM: the invoice unit column says "kg", quantity 500.
- **Line origin** TR: the invoice does not state origin; it comes from the A.TR / certificate of origin and the filed declaration. ORG-01 is therefore left out of both lists.
- **Freight split.** The broker added the whole forwarder invoice (BGN 547.63) as AK, with BA = 0, even though the route ends in Devnya, inside the EU. A broker should confirm that this is the expected treatment; the amount is not a field in expected.json.
- **ORG-02** is in `must_not`: preference 400 is claimed, and an A.TR is in the packet.
- **The temporary storage (G4/ДВС)** documents were prepared and filed by the same broker, so they are treated as reference, not as input `temporary_storage` documents.

Anonymised: no. Status: draft, not verified by a broker.
