/**
 * The one formatter (DESIGN.md §7). Components never call toFixed or concatenate numbers.
 *
 * Numeric values arrive from the API as decimal strings and are formatted from the
 * string, so no precision is lost through binary floats.
 */

export type Locale = "bg" | "en";
export const LOCALES: readonly Locale[] = ["bg", "en"];

const INTL_LOCALE: Record<Locale, string> = { bg: "bg-BG", en: "en-GB" };

export const NBSP = String.fromCharCode(0x00a0); // between a value and its unit
export const NNBSP = String.fromCharCode(0x202f); // digit grouping where the locale groups with a space
export const THIN_SPACE = String.fromCharCode(0x2009); // inside grouped commodity codes

type Numeric = string | number;

const numberFormats = new Map<string, Intl.NumberFormat>();

function numberFormat(locale: Locale, options: Intl.NumberFormatOptions): Intl.NumberFormat {
  const key = `${locale}|${JSON.stringify(options)}`;
  let format = numberFormats.get(key);
  if (!format) {
    format = new Intl.NumberFormat(INTL_LOCALE[locale], { useGrouping: "always", ...options });
    numberFormats.set(key, format);
  }
  return format;
}

function isNumeric(value: Numeric): boolean {
  return value !== "" && Number.isFinite(Number(value));
}

function formatDecimal(value: Numeric, locale: Locale, options: Intl.NumberFormatOptions): string {
  if (!isNumeric(value)) return String(value);
  const input = typeof value === "number" ? value : (value as Intl.StringNumericLiteral);
  return numberFormat(locale, options)
    .formatToParts(input)
    .map((part) => (part.type === "group" && part.value.trim() === "" ? NNBSP : part.value))
    .join("");
}

/** 1 234,56 (bg) · 1,234.56 (en). Keeps the value's own decimals unless told otherwise. */
export function formatNumber(value: Numeric, locale: Locale, maxFractionDigits = 20): string {
  return formatDecimal(value, locale, { maximumFractionDigits: maxFractionDigits });
}

/**
 * A stored decimal as the user edits it: grouped and with the locale's decimal mark, but
 * no unit, and keeping the value's own decimals (29800.00 -> 29 800,00 in bg).
 */
export function formatEditable(value: string, locale: Locale): string {
  if (!isNumeric(value)) return value;
  const fraction = value.split(".")[1]?.length ?? 0;
  return formatDecimal(value, locale, {
    minimumFractionDigits: fraction,
    maximumFractionDigits: fraction,
  });
}

/**
 * What the user typed back to a stored decimal: "29 800,00" (bg) or "29,800.00" (en) ->
 * "29800.00". A dot is also taken as the decimal mark in bg. Anything that is not a
 * plain number comes back trimmed but otherwise unchanged, for the server to judge.
 */
export function parseEditable(text: string, locale: Locale): string {
  const trimmed = text.trim();
  let digits = "";
  for (const char of trimmed) {
    if ((char >= "0" && char <= "9") || char === "-") digits += char;
    else if (char === (locale === "bg" ? "," : ".") || (locale === "bg" && char === ".")) digits += ".";
    else if (char.trim() === "" || (locale === "en" && char === ",")) continue;
    else return trimmed;
  }
  return isNumeric(digits) ? digits : trimmed;
}

/** 48 320,00 EUR (bg) · 48,320.00 EUR (en): two decimals, ISO code after the amount. */
export function formatMoney(amount: Numeric, currency: string, locale: Locale): string {
  const number = formatDecimal(amount, locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${number}${NBSP}${currency}`;
}

/** 1 226,5 kg: up to 3 decimals, trailing zeros trimmed. The inspector shows the exact value. */
export function formatMass(kg: Numeric, locale: Locale): string {
  return `${formatDecimal(kg, locale, { maximumFractionDigits: 3 })}${NBSP}kg`;
}

/** 240 PCE: the unit code; the component shows the unit name on hover. */
export function formatQuantity(value: Numeric, unit: string, locale: Locale): string {
  return `${formatNumber(value, locale)}${NBSP}${unit}`;
}

/** 2,2% (bg) · 2.2% (en), from a percentage value such as "2.2". */
export function formatPercent(value: Numeric, locale: Locale): string {
  if (!isNumeric(value)) return String(value);
  return formatDecimal(Number(value) / 100, locale, {
    style: "percent",
    maximumFractionDigits: 2,
  });
}

/** 8481 80 81 90: CN/TARIC codes grouped 4-2-2-2 with thin spaces. Other codes unchanged. */
export function formatCommodityCode(code: string): string {
  const digits = code.replaceAll(" ", "");
  const isDigits = digits.length > 0 && [...digits].every((char) => char >= "0" && char <= "9");
  if (!isDigits || digits.length < 4 || digits.length % 2 !== 0) return code;
  const groups = [digits.slice(0, 4)];
  for (let index = 4; index < digits.length; index += 2) groups.push(digits.slice(index, index + 2));
  return groups.join(THIN_SPACE);
}

/** Digits only, for copying a grouped code. */
export function commodityCodeDigits(formatted: string): string {
  return [...formatted].filter((char) => char >= "0" && char <= "9").join("");
}

const DATE_OPTIONS: Record<Locale, Intl.DateTimeFormatOptions> = {
  bg: { day: "2-digit", month: "2-digit", year: "numeric" },
  en: { day: "numeric", month: "short", year: "numeric" },
};

/** 01.10.2026 (bg) · 1 Oct 2026 (en), from an ISO date (YYYY-MM-DD). */
export function formatDate(isoDate: string, locale: Locale): string {
  const date = new Date(`${isoDate.slice(0, 10)}T00:00:00Z`);
  if (Number.isNaN(date.getTime())) return isoDate;
  const parts = new Intl.DateTimeFormat(INTL_LOCALE[locale], {
    ...DATE_OPTIONS[locale],
    timeZone: "UTC",
  }).formatToParts(date);
  // Drop trailing literal text such as the Bulgarian " г." so dates stay compact in tables.
  const lastField = parts.findLastIndex((part) => part.type !== "literal");
  return parts
    .slice(0, lastField + 1)
    .map((part) => part.value)
    .join("");
}

/** 17.09.2026 12:00 (bg) · 17 Sept 2026 12:00 (en), from a local ISO date-time. */
export function formatDateTime(isoDateTime: string, locale: Locale): string {
  const time = isoDateTime.slice(11, 16);
  return time ? `${formatDate(isoDateTime, locale)} ${time}` : formatDate(isoDateTime, locale);
}

/** TR: ISO-2 country code as printed in the draft. */
export function formatCountry(code: string): string {
  return code.toUpperCase();
}

/** Türkiye / Турция: the full country name, for hover text. */
export function countryName(code: string, locale: Locale): string {
  const names = new Intl.DisplayNames([INTL_LOCALE[locale]], { type: "region" });
  try {
    return names.of(code.toUpperCase()) ?? code;
  } catch {
    return code;
  }
}
