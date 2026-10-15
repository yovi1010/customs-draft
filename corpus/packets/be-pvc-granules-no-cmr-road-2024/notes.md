# be-pvc-granules-no-cmr-road-2024

Source folder: `Other/SET_3` (the duplicate archive `03. SET_3.rar` was ignored).

## Shipment

22.5 t of PVC suspension resin (one invoice line, "PVC INOVYN 267RD", HS 390410), of Belgian origin, sold by a Turkish trader and shipped by one truck from Istanbul to Haskovo, Bulgaria. 18 manufacturer's big bags of 1250 kg on pallets, net 22 500 kg, gross 22 840 kg. Incoterm FCA Istanbul; the freight forwarder's invoice (1250 EUR = 2444.79 BGN) was added as the AK freight addition on the filed declaration. Turkish export declaration and T1 transit, release for free circulation with an A.TR (procedure 40 00, additional procedure 9TR, preference 100). The filed H1 declaration was accepted on 2024-02-15. Same trade lane and parties as `be-pvc-granules-road-2024` (SET_5) and the holdout `be-pvc-granules-extra-cmr-road-2024` (SET_4), about a month earlier.

## What this packet tests

- **No CMR in the folder.** The filed declaration references a road consignment note "0904/12022024", but it was not supplied. Packages and masses come from the invoice "MARKS" box, the packing list, the A.TR, the certificate of origin and the export/transit declarations.
- **A.TR plus a non-preferential certificate of origin** for goods of EU (Belgian) origin re-exported from Turkey.
- **Turkish e-Fatura** next to the commercial invoice (quantity 22 500 KG, price 0.92 EUR per KG; dated 08.02 while the commercial invoice says 09.02).
- **Grade name drift**: invoice, A.TR, certificate of origin and export declaration say "267RD"; the packing list says only "PVC INOVYN 267".
- **Merged PDF**: the Turkish export declaration and the T1 transit item list are in one file (named "other_transport_doc").
- **Reverse sides scanned**: the A.TR reverse side is page 2 of its file; the certificate of origin reverse side is a separate file (typed `other`).
- Big bags on pallets: the documents say "18 BIGBAGS" / "18 BI", the export declaration "18 PALET", the filed declaration 18 x PX.

## Files

| Original filename | New filename | Role |
|---|---|---|
| commercial_invoice.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| e_faktura.pdf | files/02-e-invoice.pdf | input: e_invoice |
| packing_list.pdf | files/03-packing-list.pdf | input: packing_list |
| movement_certificate.pdf | files/04-atr.pdf | input: atr (p.2 = reverse side) |
| certificate_origin.pdf | files/05-certificate-of-origin.pdf | input: certificate_of_origin |
| rules_certificate_origin.pdf | files/06-certificate-of-origin-back.pdf | input: other (reverse side of the certificate of origin) |
| freight_forward.pdf | files/07-freight-invoice.pdf | input: freight_invoice |
| other_transport_doc.pdf | files/08-export-declaration.pdf | input: export_declaration (p.1); transit_declaration item list (p.2). Despite the file name, not a CMR |
| transit_certificate.pdf | files/09-transit-declaration.pdf | input: transit_declaration (T1 accompanying document) |
| 01.custom_declaration.pdf | reference/01-filed-declaration.pdf | reference: filed H1 declaration 24BG003012022758R0 (3 pages, "КОПИЕ" print) |
| 02. 3.24BG003012022758R0.pdf | reference/02-merged-packet-with-declaration.pdf | reference: 14-page merged scan of the whole packet, including the filed declaration (pp. 2-4); kept as reference because it contains the answer |
| 03. SET_3.rar | (not copied) | archive, ignored |

## Uncertain values

- **must DOC-01**: no CMR, B/L or other carrier document is in the folder, only customs transit documents. If the rule counts a T1 transit declaration as a transport document, DOC-01 should move to must_not.
- **Line origin "BE".** The invoice and the certificate of origin say Belgium; the filed declaration declares origin "EU". A broker should decide between BE and EU.
- **packages_kind "PX"** from the filed declaration (18 x PX). The commercial documents describe big bags (JB) on pallets.
- **commodity_code "3904100080"**: as filed (HS 390410, CN 00, TARIC 80). The Turkish export code is 39041000 00 19; the e-Fatura GTIP is 390410000019.
- **Line quantity/unit "22.5 TNE"**: the commercial invoice states 22,50 MT; the e-Fatura states 22 500 KG.
- **Line matcher "PVC INOVYN 267"** is deliberately short so it also matches the packing list wording.
- **must_not ORG-02**: the A.TR is present, and no preference is claimed (preference 100, additional procedure 9TR).
- **must_not INC-01**: FCA with a freight invoice of 1250 EUR present.
- The filed declaration lists a "CERTIFICATE OF ANALISYS" among the supporting documents; it is not in the folder.

Anonymised: no. Status: draft, not verified by a broker.
