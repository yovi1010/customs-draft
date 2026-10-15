# tr-soap-noodles-sea-2020

Source folder: `Other/SET_6` (`1X40 SOAP NOODLES-TR-21.05.2020`; the duplicate `SET_6.rar` was ignored).

## Shipment

One 40' HC container (ARKU8448395) of soap noodles 80/20 (soap base for toilet soap) in 22 big bags, 22 000 kg net / 22 440 kg gross, shipped by sea from Mersin (TR) to Varna (BG), then trucked to the importer's warehouse. Incoterm CIF Varna. The invoice has one goods row (22 000 kg at USD 0.85 = USD 18 700.00) and a credit-note deduction of USD 118.80 for damaged big bags, giving a total of USD 18 581.20. Released for free circulation (H1, procedure 4000) on 21.05.2020 with customs-union preference (4/17 = 400) on the strength of the A.TR. The carrier agent's local Varna charges (BGN 479.18) were declared under code BC and deducted from the customs value (value declaration box 21).

## What this packet is good for testing

- Credit note bundled into the commercial-invoice PDF: invoice row amount (18 700.00) differs from the invoice total (18 581.20) because of a documented deduction. The expected line amount follows the filed declaration (4/14 = 18 581.20).
- One PDF holding several documents: invoice, credit note, e-mail thread and photos (8 pages).
- A.TR (customs union) as the preference document instead of a proof of preferential origin, plus a separate non-preferential certificate of origin.
- Single line, bulk goods in big bags, mass in kg used as quantity.
- Local post-arrival charges invoice that must be deducted, not added (CIF).

## Files

| Original filename | New filename | Role |
|---|---|---|
| COMMERCIAL INVOICE.pdf | files/01-commercial-invoice.pdf | input: commercial_invoice (p1), credit note (p2), e-mails (p3-6), photos (p7-8) |
| PACKING LIST.pdf | files/02-packing-list.pdf | input: packing_list |
| BILL OF LADING.pdf | files/03-bill-of-lading.pdf | input: bill_of_lading |
| A.TR.pdf | files/04-atr.pdf | input: atr |
| CERTIFICATE OF ORIGIN.pdf | files/05-certificate-of-origin.pdf | input: certificate_of_origin |
| CERTIFICATE OF ANALYSIS.pdf | files/06-certificate-of-analysis.pdf | input: certificate_of_analysis |
| INSURANCE.pdf | files/07-insurance.pdf | input: insurance |
| NOA-18.05.2020.pdf | files/08-arrival-notice.pdf | input: arrival_notice |
| 5000011387.pdf | files/09-freight-invoice.pdf | input: freight_invoice (local charges, BC deduction) |
| 5000011388.pdf | files/10-freight-invoice.pdf | input: freight_invoice (destination trucking) |
| Transport Form.pdf | files/11-transport-order.pdf | input: transport_order |
| 0.1 20BG002002029869R8.pdf | reference/01-filed-declaration.pdf | reference: released declaration (MRN) |
| 0.2 200000131177940H000393.pdf | reference/02-declaration-submitted.pdf | reference: same declaration printed under its LRN |
| 0.2 ДДС.pdf | reference/03-vat-payment.pdf | reference: VAT payment order |
| 0.3 ДЕКЛАРАЦИЯ СТОЙНОСТ.pdf | reference/04-value-declaration.pdf | reference: D.V.1 value declaration prepared by the broker |
| 0.4. ИЗЧИСЛЯВАНЕ НА НАЛОЗИ.pdf | reference/05-duty-calculation.pdf | reference: TARIC duty calculation |
| Notification Letter - [forwarder].pdf | reference/06-notification-letter.pdf | reference: broker's nomination letter to the carrier agent; it states the tariff number, so it would leak the answer |
| НАРЕЖДАНЕ ЗА ЕКСПЕДИЦИЯ.pdf | reference/07-expedition-order.pdf | reference: carrier agent's container release order, stamped by customs with the declaration number after clearance |

## Values I was unsure about

- **Line amount.** I used `18581.20` (the declaration's item price, after the credit-note deduction), not the invoice row's `18700.00`. For this reason VAL-01 is in neither `must` nor `must_not`: whether it should fire depends on how the pipeline treats the credit-note row.
- **packages_kind.** I used `JB` (big bag): the invoice says "Bigbag" and the B/L says "BAGS", but the filed declaration used `PC` (parcel). A broker should confirm.
- **incoterm_place.** `VARNA` as written on the declaration; the invoice says "CIF Port of Varna".
- **Transport Form** (the importer's trucking order to the carrier agent) is kept as an input `transport_order`, because it contains nothing the declaration answers. Its 22 000 kg is the net weight, not gross.
- **Expedition order** went to `reference` because it carries the customs stamp with the declaration number. It could also be treated as a `delivery_order` input if the stamp were redacted.
- MASS-02 and ORG-01/ORG-02 are in `must_not`: net < gross; the invoice, A.TR and certificate of origin all give Turkey; and the A.TR is present for the preference.

Anonymised: no. Status: draft, not verified by a broker.
