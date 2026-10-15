# be-pvc-granules-road-2024

Source folder: `Other/SET_5`

## Shipment

22.5 t of PVC suspension resin (one invoice line, "PVC INOVYN 267RC", HS 390410), of Belgian origin, sold by a Turkish trader and shipped by one truck from Istanbul to Haskovo, Bulgaria. 18 manufacturer's big bags of 1250 kg on pallets, net 22 500 kg, gross 22 840 kg. Incoterm FCA Istanbul; the freight forwarder's invoice (1250 EUR = 2444.79 BGN) was added as the AK freight addition on the filed declaration. Turkish T1 transit, release for free circulation with an A.TR (procedure 40 00, additional procedure 9TR). The filed H1 declaration was accepted on 2024-03-15. Same trade lane and parties as the holdout packet `be-pvc-granules-extra-cmr-road-2024`, one month later.

## What this packet tests

- **No packing list.** Packaging and masses come from the invoice "MARKS" box, the CMR, the A.TR and the export/transit declarations. (The filed declaration still references a packing list "11032024", which is not in the folder.)
- **A.TR plus a non-preferential certificate of origin** for goods of EU (Belgian) origin re-exported from Turkey.
- **Turkish e-Fatura** next to the commercial invoice (quantity in KG, price per KG).
- **Grade name conflict:** the commercial invoice, CMR, A.TR and certificate of origin say "267RC"; the e-Fatura and the Turkish export declaration say "267RD".
- **Typo in a date:** CMR box 21 reads "12.03.2042" (should be 2024).
- **Reverse side of the certificate of origin scanned as a separate file** (`06-certificate-of-origin-back.pdf`, typed `other`): it holds only printed filling rules.
- **Transit item list and transit accompanying document in one PDF.**
- Big bags on pallets: the documents say "18 BIGBAGS", the filed declaration declares 18 x PX (pallet).

## Files

| Original filename | New filename | Role |
|---|---|---|
| commercial_invoice.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| e_faktura.pdf | files/02-e-invoice.pdf | input: e_invoice |
| cmr.pdf | files/03-cmr.pdf | input: cmr |
| a_tr.pdf | files/04-atr.pdf | input: atr (p.2 = reverse side) |
| certificate_of_origin.pdf | files/05-certificate-of-origin.pdf | input: certificate_of_origin |
| rules_of_origin.pdf | files/06-certificate-of-origin-back.pdf | input: other (reverse side of the certificate of origin) |
| freight_forwarding_inv.pdf | files/07-freight-invoice.pdf | input: freight_invoice |
| cargo_details.pdf | files/08-export-declaration.pdf | input: export_declaration (Turkish export declaration, despite the file name) |
| transit_documents.pdf | files/09-transit-declaration.pdf | input: transit_declaration (p.1 item list, p.2 accompanying document) |
| 01 declaration.pdf | reference/01-filed-declaration.pdf | reference: filed H1 declaration 24BG003012023017R5 |
| 02 5.24BG003012023017R5.pdf | reference/02-merged-packet-with-declaration.pdf | reference: 14-page merged scan of the whole packet, including the filed declaration (pp. 3-5); kept as reference because it contains the answer |
| SET_5.rar | (not copied) | archive, ignored |

## Uncertain values

- **Line origin "BE".** The invoice and the certificate of origin say Belgium; the filed declaration declares origin "EU". A broker should decide whether the expected value is BE or EU.
- **packages_kind "PX".** Taken from the filed declaration (18 x PX). The documents describe the packages as big bags (JB) on pallets.
- **commodity_code "3904100080".** As filed: HS 390410, CN 00, TARIC 80. The Turkish GTIP on the e-Fatura is 390410000019.
- **Line quantity/unit "22.5 TNE".** The commercial invoice states 22,50 MT; the e-Fatura states 22 500 KG.
- **Line matcher "PVC INOVYN 267R"** is deliberately short so it matches both the "267RC" and the "267RD" spelling.
- **must_not ORG-02:** the A.TR is present. The filed declaration shows preference 100 (erga omnes) with the 9TR additional procedure.
- **must_not PKG-01:** only the CMR states a package count among the documents the rule compares (no packing list or B/L); invoice, A.TR and export/transit declarations all say 18.

Anonymised: no. Status: draft, not verified by a broker.
