# tr-soap-noodles-road-2020

Source folder: `Other/SET_11` (`22000 КГ SOAP NOODLES-TR-24.04.2020`). The duplicate `.rar` archives were ignored.

Holdout: do not look at this packet while tuning prompts or rules; score it only at the end of a milestone.

## Shipment

22,000 kg net (22,440 kg gross) of vegetable soap noodles 80/20 (TFM 78%), a base for making toilet soap. They were packed in 22 one-tonne big bags. A Turkish producer in Gaziantep sold them to a Bulgarian importer, which is also the declarant. The goods went by Turkish road truck from Gaziantep to Devnya (customs office Varna-West) under a Turkish NCTS T1 transit. Incoterm CIP Devnya, invoice total USD 19800.00 (0.90 USD/kg). The invoice has one line. Insurance is covered by the seller (HDI cargo certificate for USD 19,800). CIP includes freight and insurance, so the declaration has no additions. Release for free circulation (procedure 4000) with preference 400 (A.TR). Duty 0, VAT 20%.

## Good for testing

- A **Turkish e-Fatura next to the commercial invoice** (same number, AKK2020000000173, same total). Lines must not be duplicated.
- **CIP**: no freight or insurance addition is needed, and an insurance certificate is present.
- A **T1 transit declaration** (Turkish NCTS printout in Turkish) instead of a TIR carnet.
- **Big bags**, where the package kind disagrees across documents: the invoice says "Bigbag", the CMR says "PALLET", the transit and export documents say "KAP", and the filed declaration says `PC` (colli). The count of 22 agrees everywhere.
- **A.TR** for the customs-union preference.
- An export declaration and transit document with a 6-digit or national HS code (`340120`, `3401201000` 00 00) that matches the import code.
- A handwritten consignee remark on the CMR (box 24), apparently noting damage to some bags. It does not change the declared values.

## Files

| Original filename | New filename | Role |
|---|---|---|
| COMMERCIAL INVOICE.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice |
| E-FATURA.pdf | files/02-e-invoice.pdf | input: e_invoice (Turkish e-Fatura) |
| PACKING LIST.pdf | files/03-packing-list.pdf | input: packing_list |
| CMR.pdf | files/04-cmr.pdf | input: cmr |
| A.TR.pdf | files/05-atr.pdf | input: atr |
| EXPORT.pdf | files/06-export-declaration.pdf | input: export_declaration (Turkish export declaration) |
| ТРАНЗИТ.pdf | files/07-transit-declaration.pdf | input: transit_declaration (TR NCTS T1, 20TR27010000303703) |
| INSURANCE.pdf | files/08-insurance.pdf | input: insurance (insurer's cargo insurance certificate) |
| CERTIFICATE OF ANALYSIS.pdf | files/09-certificate-of-analysis.pdf | input: certificate_of_analysis |
| 0 20BG002002028289R0.pdf | reference/01-filed-declaration.pdf | reference: accepted H1 import declaration (MRN) |
| 0 20BG002002028287U6.pdf | reference/02-temporary-storage-declaration.pdf | reference: temporary storage declaration (MRN) |
| 0 200000131177940H000382.pdf | reference/03-declaration-lrn-print.pdf | reference: the import declaration printed under its LRN |
| 0 200000131177940W000176.pdf | reference/04-temporary-storage-lrn-print.pdf | reference: the temporary storage declaration printed under its LRN |
| 0 ДЕКЛАРАЦИЯ СТОЙНОСТ.pdf | reference/05-value-declaration.pdf | reference: D.V.1 value declaration prepared by the broker |
| 0 ИЗЧИСЛЯВАНЕ НА НАЛОЗИ.pdf | reference/06-duty-calculation.pdf | reference: TARIC duty calculation |
| 0 ДВС.xlsx | reference/07-temporary-storage-manifest.xlsx | reference: broker's temporary storage manifest form |

This folder has no broker-prepared "ДЕКЛАРАЦИЯ ЗАСТРАХОВКА". `INSURANCE.pdf` is a certificate issued by the insurer, so it is an input.

## Values I was unsure about

- **packages_kind is not set and is ignored.** The filed declaration says `PC` (Колет), but its own description says "22 БИГ БЕГСА ПО 1000 КГ" (big bags, which would be `JB`). The CMR says "PALLET". A broker should decide whether the expected value is `PC` (as filed) or `JB` (as described).
- **incoterm_place DEVNYA.** This is what the invoice ("CIP Devnya") and the filed declaration say. The Turkish export declaration says "CIP GAZIANTEP".
- **Line quantity 22000 KGM.** This is the invoice quantity column (22.000 KG at 0.90 USD), and it equals the net mass.
- **INC-01 in must_not.** CIP does not need a freight or insurance addition. The filed declaration has no AK addition.
- **ORG-01 not listed.** The A.TR has no origin field to compare.
- declaration_date 2020-04-24 is the date on the accepted declaration (field "Дата").
- The TARIC duty calculation (reference, dated 23.04.2020) uses a gross mass of 22400. Every input and the filed declaration say 22440, so this is a typo in the reference.
- The insurance certificate gives the goods mass as 22,000 kg (net), while the other documents show a gross of 22,440 kg. This is not a gross-mass disagreement.

Anonymised: no. Status: draft, not verified by a broker.
