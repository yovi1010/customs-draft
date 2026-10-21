import {
  commodityCodeDigits,
  countryName,
  formatCommodityCode,
  formatCountry,
  formatDate,
  formatDateTime,
  formatEditable,
  formatMass,
  formatMoney,
  formatNumber,
  formatPercent,
  formatQuantity,
  NBSP,
  NNBSP,
  parseEditable,
  THIN_SPACE,
} from "./format";

// Write expected strings with readable markers: "_" = narrow no-break space (grouping),
// "~" = no-break space (value-unit), "|" = thin space (code groups).
const s = (text: string) =>
  text.replaceAll("_", NNBSP).replaceAll("~", NBSP).replaceAll("|", THIN_SPACE);

describe("numbers", () => {
  test.each([
    ["1234.56", "bg", "1_234,56"],
    ["1234.56", "en", "1,234.56"],
    ["48320", "bg", "48_320"],
    ["0.5", "bg", "0,5"],
    ["12345678901234567.123456789", "en", "12,345,678,901,234,567.123456789"],
  ] as const)("formatNumber(%s, %s)", (value, locale, expected) => {
    expect(formatNumber(value, locale)).toBe(s(expected));
  });

  test("non-numeric input is shown as is, never as NaN", () => {
    expect(formatNumber("n/a", "bg")).toBe("n/a");
    expect(formatMoney("", "EUR", "en")).toBe(s("~EUR"));
  });
});

describe("money, mass, quantity, percent", () => {
  test.each([
    ["48320", "bg", "48_320,00~EUR"],
    ["48320", "en", "48,320.00~EUR"],
    ["0.005", "en", "0.01~EUR"],
  ] as const)("formatMoney(%s, %s)", (value, locale, expected) => {
    expect(formatMoney(value, "EUR", locale)).toBe(s(expected));
  });

  test.each([
    ["1226.500", "bg", "1_226,5~kg"],
    ["1226.500", "en", "1,226.5~kg"],
    ["0.1234", "en", "0.123~kg"],
    ["1226", "bg", "1_226~kg"],
  ] as const)("formatMass(%s, %s)", (value, locale, expected) => {
    expect(formatMass(value, locale)).toBe(s(expected));
  });

  test("formatQuantity keeps the unit code", () => {
    expect(formatQuantity("240", "PCE", "bg")).toBe(s("240~PCE"));
    expect(formatQuantity("1500", "KGM", "en")).toBe(s("1,500~KGM"));
  });

  test.each([
    ["2.2", "bg", "2,2%"],
    ["2.2", "en", "2.2%"],
    ["0", "en", "0%"],
  ] as const)("formatPercent(%s, %s)", (value, locale, expected) => {
    expect(formatPercent(value, locale)).toBe(expected);
  });
});

describe("codes, dates, countries", () => {
  test.each([
    ["8481808190", "8481|80|81|90"],
    ["84818081", "8481|80|81"],
    ["848180", "8481|80"],
    ["8481 80 81 90", "8481|80|81|90"],
    ["BG12345", "BG12345"],
    ["848", "848"],
  ])("formatCommodityCode(%s)", (code, expected) => {
    expect(formatCommodityCode(code)).toBe(s(expected));
  });

  test("copying a grouped code gives digits only", () => {
    expect(commodityCodeDigits(formatCommodityCode("8481808190"))).toBe("8481808190");
  });

  test.each([
    ["2026-10-01", "bg", "01.10.2026"],
    ["2026-10-01", "en", "1 Oct 2026"],
    ["2026-10-01T23:30:00Z", "bg", "01.10.2026"],
    ["not a date", "en", "not a date"],
  ] as const)("formatDate(%s, %s)", (value, locale, expected) => {
    expect(formatDate(value, locale)).toBe(expected);
  });

  test("a local date-time keeps its hours and minutes", () => {
    expect(formatDateTime("2026-10-18T12:05:00", "bg")).toBe("18.10.2026 12:05");
    expect(formatDateTime("2026-10-18", "en")).toBe("18 Oct 2026");
  });

  test("countries show the ISO code, with the name for hover", () => {
    expect(formatCountry("tr")).toBe("TR");
    expect(countryName("TR", "en")).toBe("Türkiye");
    expect(countryName("DE", "bg")).toBe("Германия");
  });
});

describe("editing numbers", () => {
  test.each([
    ["29800.00", "bg", "29_800,00"],
    ["29800.00", "en", "29,800.00"],
    ["1226.5", "bg", "1_226,5"],
    ["240", "en", "240"],
    ["n/a", "bg", "n/a"],
  ] as const)("formatEditable(%s, %s)", (value, locale, expected) => {
    expect(formatEditable(value, locale)).toBe(s(expected));
  });

  test.each([
    ["29_800,00", "bg", "29800.00"],
    ["29 800,00", "bg", "29800.00"],
    ["29800.5", "bg", "29800.5"],
    ["29,800.00", "en", "29800.00"],
    [" 1999.00 ", "en", "1999.00"],
    ["-12,5", "bg", "-12.5"],
    ["12 kg", "en", "12 kg"],
    ["1.234,56", "bg", "1.234,56"],
  ] as const)("parseEditable(%s, %s)", (text, locale, expected) => {
    expect(parseEditable(s(text), locale)).toBe(expected);
  });

  test("a formatted value parses back to itself", () => {
    for (const locale of ["bg", "en"] as const) {
      expect(parseEditable(formatEditable("1234567.890", locale), locale)).toBe("1234567.890");
    }
  });
});
