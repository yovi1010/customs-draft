# tr-perlite-filter-aid-road-2020

Source folder: `Other/SET_10` (`20240 КГ PERLITE FILTER AID-TR-23.03.2020`). The duplicate `.rar` archives and the Office lock file `~$КЛАРАЦИЯ СТОЙНОСТ.docx` were ignored.

## Shipment

20,240 kg net (20,540 kg gross) of expanded perlite filter aid (10-160 micron) in 1012 bags of 20 kg. A Turkish producer in Gaziantep sold it to a Bulgarian importer, which is also the declarant. The goods went by road (one truck with a trailer) from Gaziantep to Varna-West under a TIR carnet, with an NCTS transit declaration opened in Bulgaria. Incoterm EXW Gaziantep, invoice total USD 5566.00 (275 USD per tonne). The invoice has one line. Freight is a separate invoice from a Bulgarian forwarder: BGN 3559.60, filed as addition AK. The goods were not insured. Release for free circulation (procedure 4000) with preference 400 (customs union, A.TR). Duty 0, VAT 20%.

## Good for testing

- An EXW invoice with the freight addition coming from a **separate freight invoice in another currency** (BGN, while the goods invoice is in USD).
- **TIR carnet + Bulgarian transit declaration** next to the CMR. The transit declaration has package kind `PC` and HS `25301000`, which differs from the filed code.
- **A.TR** as the preference document (customs union), with no origin field.
- An **export declaration** with a different HS code (`25301000`) from the import (`6806209000`), so a draft must not copy the export HS code.
- Supporting documents that are not used for values: a certificate of analysis and a 9-page safety data sheet.
- Every document agrees on gross mass (20540) and package count (1012), so the consistency rules must stay quiet.

## Files

| Original filename | New filename | Role |
|---|---|---|
| COMMERCIAL INVOICE.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| PACKING LIST.pdf | files/02-packing-list.pdf | input: packing_list |
| CMR.pdf | files/03-cmr.pdf | input: cmr |
| A.TR.pdf | files/04-atr.pdf | input: atr |
| EXPORT.pdf | files/05-export-declaration.pdf | input: export_declaration (Turkish export declaration) |
| TIR CARNET.pdf | files/06-tir-carnet.pdf | input: tir_carnet (cover + voucher 2 manifest) |
| ТРАНЗИТ.pdf | files/07-transit-declaration.pdf | input: transit_declaration (BG NCTS, 20BG00101120649639) |
| 000002155-22.03.2020.pdf | files/08-freight-invoice.pdf | input: freight_invoice (BGN 3559.60) |
| FILTERAID_ANALYSIS_REPORT.pdf | files/09-certificate-of-analysis.pdf | input: certificate_of_analysis |
| Perlite-SDS_EN.pdf | files/10-safety-data-sheet.pdf | input: safety_data_sheet |
| 0 20BG002002027049R3.pdf | reference/01-filed-declaration.pdf | reference: accepted H1 import declaration (MRN) |
| 0 20BG002002027047U0.pdf | reference/02-temporary-storage-declaration.pdf | reference: temporary storage declaration (MRN) |
| 0 200000131177940H000363.pdf | reference/03-declaration-lrn-print.pdf | reference: the import declaration printed under its LRN |
| 0 200000131177940W000174.pdf | reference/04-temporary-storage-lrn-print.pdf | reference: the temporary storage declaration printed under its LRN |
| 0 ДЕКЛАРАЦИЯ СТОЙНОСТ.pdf | reference/05-value-declaration.pdf | reference: D.V.1 value declaration prepared by the broker |
| 0 ИЗЧИСЛЯВАНЕ НА НАЛОЗИ.pdf | reference/06-duty-calculation.pdf | reference: TARIC duty calculation |
| 0 ДВС.xlsx | reference/07-temporary-storage-manifest.xlsx | reference: broker's temporary storage manifest form |
| ДЕКЛАРАЦИЯ ЗАСТРАХОВКА.pdf | reference/08-insurance-declaration.pdf | reference: insurance declaration (see below) |

**Insurance declaration.** The document is addressed to the customs office and written on the letterhead of the importing company, which is also the declarant. It is dated on the declaration day (23.03.2020) and says the goods were *not insured*. It gives no insurance amount. It is a statement the declarant prepares when lodging the declaration, not a document received from the supplier or an insurer, so it is classed as a reference. The filed declaration's AK addition (3559.60) equals the freight invoice alone, which agrees with "not insured".

## Values I was unsure about

- **Line quantity/unit omitted.** The invoice's "Quantity (box)" column says 1012 (packages), while the unit price is per tonne (275 USD/Ton × 20.24 t = 5566.00). Neither "1012 PCE" nor "20.24 TNE" appears as an explicit invoiced quantity with a Rec. 20 unit, and 6806209000 has no supplementary unit. A broker should decide.
- **packages_kind `BG`.** This is what was filed: 6/9 "BG Торба", and the description reads "1012 ТОРБИ ПО 20 КГ". The invoice calls the packages "box", the CMR and export declaration say "KAP" (generic package) and the transit declaration says `PC`.
- **INC-01 not listed in either array.** The Incoterm is EXW and a freight invoice is present, but no insurance document is among the inputs, because the insurance declaration is a reference. Whether INC-01 should fire depends on whether the rule needs freight only or freight and insurance.
- **ORG-01 not listed.** An A.TR certifies customs-union free-circulation status and has no origin field, so there is nothing to compare with the invoice origin.
- **commodity_code 6806209000.** The filed declaration has CN 68062090 + TARIC 00. The invoice and packing list say 68062090, while the Turkish export and transit documents say 25301000 (unexpanded perlite).
- The D.V.1 calculation sheet states "5560.00 USD" in box 11(a), but its BGN total (10079.75 = 5566.00 × 1.81095) and the filed declaration use 5566.00. This looks like a typo in the reference.
- The insurance declaration cites invoice "GIB2020000000020", which is the Turkish e-invoice number shown on the export declaration. The commercial invoice reference is BG202004.
- declaration_date 2020-03-23 is the date on the accepted declaration (field "Дата").

Anonymised: no. Status: draft, not verified by a broker.
