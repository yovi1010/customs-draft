# be-pvc-granules-extra-cmr-road-2024

Source folder: `Other/SET_4`

Holdout: do not look at this packet while tuning prompts or rules; score it only at the end of a milestone.

## Shipment

22.5 t of PVC suspension resin (one invoice line, "PVC INOVYN 267RD", HS 390410), of Belgian origin, sold by a Turkish trader and shipped by road from Istanbul to Haskovo, Bulgaria. 18 manufacturer's big bags of 1250 kg on pallets, net 22 500 kg, gross 22 840 kg. Incoterm FCA Istanbul; the freight forwarder's invoice (1250 EUR = 2444.79 BGN) was added as the AK freight addition on the filed declaration. The goods travelled under a Turkish T1 transit and were released for free circulation in Bulgaria with an A.TR (procedure 40 00, additional procedure 9TR: goods with an A.TR, origin other than Turkey). The filed H1 declaration was accepted on 2024-02-15.

## What this packet tests

- **Distractor documents from a sister consignment.** The folder holds two CMRs (0902 and 0904) and two freight invoices with identical goods, weights and package counts but different trucks. Only CMR 0902 / truck X9625KM and freight invoice 1900869526 belong to this invoice (CI-TR-24-064-2, truck X9625EM/X1437EM). The pipeline must not double the gross mass, packages or freight.
- **A.TR plus a non-preferential certificate of origin** for goods of EU (Belgian) origin re-exported from Turkey.
- **Turkish e-Fatura** next to the commercial invoice (quantity in KG, price per KG; the commercial invoice uses MT).
- **Export declaration and transit item list merged in one PDF** (`10-export-declaration.pdf`).
- **Big bags on pallets:** the documents say "18 BIGBAGS", the filed declaration declares 18 x PX (pallet).
- Product name variants: "267RD" on the invoice and A.TR, "267" on the packing list and CMR.

## Files

| Original filename | New filename | Role |
|---|---|---|
| commercial_invoice.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| e_faktura.pdf | files/02-e-invoice.pdf | input: e_invoice |
| packing_list.pdf | files/03-packing-list.pdf | input: packing_list |
| cmr_1.pdf | files/04-cmr.pdf | input: cmr (this consignment) |
| cmr_2.pdf | files/05-cmr.pdf | input: cmr (sister consignment, distractor) |
| A_TR.pdf | files/06-atr.pdf | input: atr (p.2 = reverse side) |
| origin_certificate.pdf | files/07-certificate-of-origin.pdf | input: certificate_of_origin (p.2 = reverse side) |
| freight_forward.pdf | files/08-freight-invoice.pdf | input: freight_invoice (this consignment) |
| freight_forward_2.pdf | files/09-freight-invoice.pdf | input: freight_invoice (sister consignment, distractor) |
| Other_document.pdf | files/10-export-declaration.pdf | input: export_declaration (p.1) + transit_declaration item list (p.2) |
| transit_document.pdf | files/11-transit-declaration.pdf | input: transit_declaration |
| 01.custom_declaraiton.pdf | reference/01-filed-declaration.pdf | reference: filed H1 declaration 24BG003012022759R9 |
| 03. 4.24BG003012022759R9.pdf | reference/02-merged-packet-with-declaration.pdf | reference: 17-page merged scan of the whole packet, including the filed declaration (pp. 5-7); kept as reference because it contains the answer |
| 02. SET_4.rar | (not copied) | archive, ignored |

## Uncertain values

- **Line origin "BE".** The invoice and the certificate of origin say Belgium; the filed declaration declares origin "EU". A broker should decide whether the expected value is BE or EU.
- **packages_kind "PX".** Taken from the filed declaration (18 x PX). The documents describe the packages as big bags (JB) on pallets.
- **commodity_code "3904100080".** As filed: HS 390410, CN 00, TARIC 80. The Turkish GTIP on the e-Fatura is 390410000019.
- **Line quantity/unit "22.5 TNE".** The commercial invoice states 22,50 MT; the e-Fatura states 22 500 KG. Either may be acceptable.
- **cmr_2 and freight_forward_2 belong to another consignment.** Inferred from the truck plates (X3389KM/X0521EM vs. X9625KM/X1437EM on the invoice, transit document and filed declaration) and from the declaration referencing only CMR 0902 and freight invoice 1900869526.
- **must_not ORG-02:** the A.TR is present, so a "preference without proof" finding must not fire. Note that the filed declaration shows preference 100 (erga omnes) with the 9TR additional procedure.
- incoterm_place "ISTANBUL" (invoice: "FCA ISTANBUL WITH ATR").

Anonymised: no. Status: draft, not verified by a broker.
