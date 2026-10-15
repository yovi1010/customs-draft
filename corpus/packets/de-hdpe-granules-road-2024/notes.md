# de-hdpe-granules-road-2024

Source folder: `Other/SET_1` (the duplicate archive `0.3 SET_1.rar` was ignored).

## Shipment

23.375 t of black HDPE pipe-grade compound granules (one invoice line, "PE - HDPE PIPE - HOSTALEN CRP100 BLACK", HS 390120), of German origin, sold by a Turkish trader from a Turkish bonded warehouse and shipped by one truck from Istanbul to Sofia, Bulgaria. 935 bags on 17 pallets, net 23 375 kg, gross 23 923 kg. Incoterm DAP Sofia, so no freight addition (the filed declaration only adds 70.00 BGN in box BC). Turkish T1 transit, temporary storage in Bulgaria on 2024-02-15, release for free circulation (procedure 40 00, preference 100, origin EU) accepted on 2024-04-22. The goods originally came from Germany via Antwerp to Ambarli in 10 containers (247.5 t); the folder carries that upstream paperwork as well.

## What this packet tests

- **Upstream paperwork for a different, larger consignment.** The Maersk B/L (10 x 40' containers, 990 bags and 25 330.5 kg each), the EU certificate of origin (247 500 kg net), the 10 German A.TRs (Germany to Turkey), the manufacturer's CIF invoice and the Turkish bonded-warehouse entry declaration all describe the earlier sea leg. The pipeline must not take package counts, masses, totals or the Incoterm (CIF) from them, and must not raise PKG-01/MASS-01 by comparing them with this truck's CMR and packing list.
- **Two certificates of origin and two kinds of A.TR**: the Istanbul chamber certificate (Germany) and the upstream EU certificate ("European Union (Germany)"); the Turkish A.TR for this truck plus 10 German A.TRs for the inbound leg.
- **Merged PDFs**: transit accompanying document + item list + an unrelated Turkish warehouse declaration in one file; inspection certificate + upstream supplier invoice in one file.
- **Description drift**: the Bulgarian temporary-storage note calls the goods "ПОЛИСТИРЕН" (polystyrene) although they are polyethylene.
- **Bags vs pallets vs "packages"**: packing list "935 BAGS ON 17 PALLETS", CMR "935 PACKAGES", filed declaration 935 x PC.
- **Long gap between arrival and declaration** (temporary storage 15.02, declaration 22.04).

## Files

| Original filename | New filename | Role |
|---|---|---|
| commercial_invoice.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| packing_list.pdf | files/02-packing-list.pdf | input: packing_list |
| CMR.pdf | files/03-cmr.pdf | input: cmr |
| A_TR.pdf | files/04-atr.pdf | input: atr (Turkey to Bulgaria) |
| certificat_origin.pdf | files/05-certificate-of-origin.pdf | input: certificate_of_origin (Istanbul chamber, Germany) |
| 0.21 some_helper_custom_doc.pdf | files/06-transit-declaration.pdf | input: transit_declaration (p.1 accompanying document, p.2 item list); p.3 other (upstream Turkish bonded-warehouse entry declaration) |
| declaration_temp_storage.pdf | files/07-temporary-storage.pdf | input: temporary_storage |
| Bill_of_Landing.pdf | files/08-bill-of-lading.pdf | input: bill_of_lading (upstream sea leg, 6 pages) |
| certificat_origin__2.pdf | files/09-certificate-of-origin.pdf | input: certificate_of_origin (upstream EU certificate) |
| inspection_certificate.pdf | files/10-inspection-certificate.pdf | input: inspection_certificate (p.1); commercial_invoice of the upstream supplier (p.2) |
| 0.0 A_TR_DE.pdf | files/11-atr.pdf | input: atr (10 upstream German A.TRs) |
| 0.2 customs_declaration_final_version.pdf | reference/01-filed-declaration.pdf | reference: filed H1 declaration 24BG005807265632R0 |
| 0.1 24BG005807265632R0__COMPLETE.pdf | reference/02-merged-packet-with-declaration.pdf | reference: 33-page merged packet (declaration, all inputs, broker invoice, a supplier "no manipulation" letter on p.9, duty payment order on pp.32-33) |
| custom_import_inv.pdf | reference/03-broker-service-invoice.pdf | reference: the broker's own invoice for the customs service (70 BGN, dated on the declaration day); produced after the fact, not an input |
| 0.3 SET_1.rar | (not copied) | archive, ignored |

## Uncertain values

- **files/11-atr.pdf was not visually inspected.** The PDF renderer could not open the 7 MB file. It has 10 pages and its name says "A_TR_DE"; the merged reference file (pp. 22-31) contains exactly 10 German A.TRs, so it is assumed to hold the same scans. Check before verifying.
- **The supplier's "no manipulation" letter** (merged reference p.9) exists only inside the merged reference PDF, not as a separate input file, so it is not in files/.
- **declaration_date 2024-04-22**: the date printed in the header of the filed declaration (the broker invoice and the duty payment carry the same date). The temporary storage date is 2024-02-15.
- **Line origin "DE".** The Istanbul certificate says Germany; the filed declaration declares origin "EU". A broker should decide between DE and EU.
- **packages_kind "PC"** as filed (935 x PC "Колет"). The documents describe bags on 17 pallets; BG (bag) or PX would also be defensible.
- **commodity_code "3901209000"**: filed as 39012090 00 0000. The transit item list and B/L give 39012090.
- **Line quantity/unit "23.375 TNE"**: the invoice states "23,375 MT" (23.375 t = 23 375 kg, confirmed by the packing list).
- **must_not PKG-01 / MASS-01**: the documents for this truck all say 935 packages and 23 923 kg. The upstream B/L and A.TRs differ but describe another consignment; a rule that compares every B/L in the packet would fire falsely.
- **must_not ORG-01**: the invoice states no origin; both certificates say Germany. **must_not ORG-02**: no preference claimed (preference 100) although an A.TR is present.
- **must_not INC-01**: DAP needs no freight addition.

Anonymised: no. Status: draft, not verified by a broker.
