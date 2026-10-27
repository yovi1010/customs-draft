import { createIntl } from "react-intl";
import type { components } from "../api/generated/schema";
import { CATALOGUES, type MessageKey, type MessageValues } from "../i18n/i18n";
import { dutyBasis, ledgerEmpty, ledgerRows, serviceRows, vatBaseRows } from "./value";

type Valuation = components["schemas"]["Valuation"];
type VatBase = components["schemas"]["VatBase"];

const intl = createIntl({ locale: "en", messages: CATALOGUES.en });
const t = (key: MessageKey, values?: MessageValues) => intl.formatMessage({ id: key }, values);

const VALUATION: Valuation = {
  method: "1",
  currency: "EUR",
  invoice_currency: "USD",
  rate: { currency: "USD", per_eur: "1.25", published_on: "2026-09-23", source: "ECB" },
  incoterm: "EXW",
  missing_rates: [],
  services: [],
  freight: "150.00",
  insurance: null,
  lines: [
    {
      line_key: "L1",
      item_price: "1000.00",
      currency: "USD",
      rate: { currency: "USD", per_eur: "1.25", published_on: "2026-09-23", source: "ECB" },
      item_price_national: "800.00",
      additions: [{ code: "AK", kind: "freight", amount: "150.00" }],
      customs_value: "950.00",
      statistical_value: "950.00",
    },
  ],
};

describe("value ledger", () => {
  test("goes from the item price through the rate and additions to the customs value", () => {
    const rows = ledgerRows(VALUATION, "L1", t, "en");
    expect(rows.map((r) => r.label)).toEqual([
      "Item price",
      "Customs rate",
      "Price in EUR",
      "Freight added",
      "Customs value",
      "Statistical value",
    ]);
    expect(rows[0]?.amount).toBe("1,000.00 USD");
    expect(rows[1]?.note).toBe("ECB, published 23 Sept 2026");
    expect(rows[3]?.amount).toBe("+150.00 EUR");
    expect(rows[4]).toMatchObject({ amount: "950.00 EUR", total: true });
  });

  test("a euro invoice has no rate step, and a missing rate says so", () => {
    const lines = VALUATION.lines.map((line) => ({ ...line, currency: "EUR", rate: null }));
    const euro = { ...VALUATION, invoice_currency: "EUR", rate: null, lines };
    expect(ledgerRows(euro, "L1", t, "en").map((r) => r.label)).not.toContain("Customs rate");
    expect(ledgerRows(VALUATION, "other", t, "en")).toEqual([]);
    const missing = { ...VALUATION, missing_rates: ["TRY"], lines: [] };
    expect(ledgerEmpty(missing, t)).toBe("Not computed: no customs rate for TRY.");
  });

  test("the duty estimate closes the ledger with its rate and basis", () => {
    const duty = {
      line_key: "L1", measure_type: "103", description: "Third country duty",
      duty_rate: "6.500 % ", percent: "6.5", preference: false, amount: "61.75",
    };  // prettier-ignore
    const last = ledgerRows(VALUATION, "L1", t, "en", duty).at(-1);
    expect(last).toMatchObject({ label: "Duty (estimate)", amount: "61.75 EUR" });
    expect(last?.note).toBe("6.5% · third-country duty");
    const specific = { ...duty, percent: null, amount: null, duty_rate: "3.000 EUR", preference: true };
    expect(dutyBasis(specific, t, "en")).toBe("3.000 EUR · preference");
  });
});

const SERVICES: Valuation = {
  ...VALUATION,
  incoterm: "CIF",
  services: [
    {
      document_id: "d1", row_id: "r1", description: "Terminal handling", kind: "handling",
      treatment: "vat_base", reason: "after_entry", addition: null, amount: "240.00",
      observation_ids: ["o1"],
    },
    {
      document_id: "d2", row_id: "r2", description: "On carriage", kind: "transport",
      treatment: "neither", reason: "vat_charged", addition: "freight", amount: "338.00",
      observation_ids: ["o2"],
    },
  ],
};  // prettier-ignore
const VAT: VatBase = {
  currency: "EUR", customs_value: "950.00", duty: "61.75", duty_complete: true,
  incidental: "240.00", total: "1251.75",
};  // prettier-ignore

describe("VAT base ledger", () => {
  test("goes from the customs value through duty and costs after entry to the VAT base", () => {
    const rows = vatBaseRows(VAT, SERVICES, t, "en");
    expect(rows.map((r) => r.label)).toEqual([
      "Customs value of all lines",
      "Duty (estimate)",
      "Terminal handling",
      "VAT base",
    ]);
    expect(rows[2]?.note).toBe("after entry, no Bulgarian VAT charged");
    expect(rows.at(-1)?.total).toBe(true);
  });

  test("is empty without a VAT base", () => {
    expect(vatBaseRows(null, SERVICES, t, "en")).toEqual([]);
  });

  test("lists every service line with where it went", () => {
    const notes = serviceRows(SERVICES, t, "en").map((r) => r.note);
    expect(notes).toEqual([
      "in the VAT base · after entry, no Bulgarian VAT charged",
      "not counted · after entry, Bulgarian VAT already charged",
    ]);
  });
});
