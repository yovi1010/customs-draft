import type { components } from "../api/generated/schema";
import type { PacketView } from "../api/packets";
import { formatDate, formatMoney, formatNumber, formatPercent, NBSP, type Locale } from "../format";
import type { MessageValues, MessageKey } from "../i18n/i18n";
import type { LedgerRow } from "../ui/ValueLedger";

type Valuation = components["schemas"]["Valuation"];
type LineDuty = components["schemas"]["LineDuty"];
type VatBase = components["schemas"]["VatBase"];
type ServiceValue = components["schemas"]["ServiceValue"];
type Translate = (key: MessageKey, values?: MessageValues) => string;

/** The value ledger of one line (projection step 6), formatted for the inspector. */
export function ledgerRows(
  valuation: Valuation | null | undefined,
  lineKey: string,
  t: Translate,
  locale: Locale,
  duty?: LineDuty,
): LedgerRow[] {
  const line = valuation?.lines.find((l) => l.line_key === lineKey);
  if (!valuation || !line) return [];
  const national = valuation.currency;
  const rows: LedgerRow[] = [
    {
      label: t("workspace.value.itemPrice"),
      amount: formatMoney(line.item_price, line.currency, locale),
    },
  ];
  // A line is priced in its own invoice's currency: a packet may hold a USD and a EUR invoice.
  if (line.currency !== national && line.rate) {
    rows.push({
      label: t("workspace.value.rate"),
      amount: `1${NBSP}${national} = ${formatNumber(line.rate.per_eur, locale)}${NBSP}${line.currency}`,
      ...(line.rate.published_on && {
        note: t("workspace.value.rateSource", { date: formatDate(line.rate.published_on, locale) }),
      }),
    });
    rows.push({
      label: t("workspace.value.priceNational"),
      amount: formatMoney(line.item_price_national, national, locale),
    });
  }
  for (const addition of line.additions ?? []) {
    rows.push({
      label: t(`workspace.value.${addition.kind}`),
      amount: `+${formatMoney(addition.amount, national, locale)}`,
      note: t("workspace.value.code", { code: addition.code }),
    });
  }
  rows.push(
    { label: t("workspace.value.customsValue"), amount: formatMoney(line.customs_value, national, locale), total: true },
    { label: t("workspace.value.statisticalValue"), amount: formatMoney(line.statistical_value, national, locale) },
  );
  if (duty) {
    rows.push({ label: t("workspace.value.duty"), amount: dutyAmount(duty, locale) ?? "—", note: dutyBasis(duty, t, locale) });
  }
  return rows;
}

/** The estimate as money, or null when the rate isn't ad valorem or no value is known. */
export function dutyAmount(duty: LineDuty, locale: Locale): string | null {
  return duty.amount != null ? formatMoney(duty.amount, "EUR", locale) : null;
}

/** "6.5% · third-country duty" or "3.000 EUR · …": what the estimate is based on. */
export function dutyBasis(duty: LineDuty, t: Translate, locale: Locale): string {
  const rate = duty.percent != null ? formatPercent(duty.percent, locale) : (duty.duty_rate ?? "").trim();
  const kind = t(duty.preference ? "workspace.value.preference" : "workspace.value.thirdCountry");
  return `${rate} · ${kind}`;
}

/** Why there is no ledger: a currency without a rate, or no value computed at all. */
export function ledgerEmpty(valuation: Valuation | null | undefined, t: Translate): string {
  if (valuation?.missing_rates.length) {
    return t("workspace.value.noRate", { currencies: valuation.missing_rates.join(", ") });
  }
  return t("workspace.value.notComputed");
}

export function dutyOf(view: PacketView, lineKey: string): LineDuty | undefined {
  return (view.state.draft.duties ?? []).find((d) => d.line_key === lineKey);
}

/** The VAT base (estimate): customs value, duty and the service costs after entry. */
export function vatBaseRows(
  vat: VatBase | null | undefined,
  valuation: Valuation | null | undefined,
  t: Translate,
  locale: Locale,
): LedgerRow[] {
  if (!vat) return [];
  const money = (amount: string) => formatMoney(amount, vat.currency, locale);
  const rows: LedgerRow[] = [
    { label: t("workspace.vat.customsValue"), amount: money(vat.customs_value) },
    {
      label: t("workspace.vat.duty"),
      amount: `+${money(vat.duty)}`,
      ...(!vat.duty_complete && { note: t("workspace.vat.dutyIncomplete") }),
    },
  ];
  for (const service of valuation?.services ?? []) {
    if (service.treatment !== "vat_base" || service.amount == null) continue;
    rows.push({
      label: serviceLabel(service, t),
      amount: `+${money(service.amount)}`,
      note: reasonText(service, valuation, t),
    });
  }
  rows.push({ label: t("workspace.vat.total"), amount: money(vat.total), note: t("workspace.vat.misv"), total: true });
  return rows;
}

/** Every service line of the packet's service invoices, and where its amount went. */
export function serviceRows(valuation: Valuation | null | undefined, t: Translate, locale: Locale): LedgerRow[] {
  return (valuation?.services ?? []).map((service) => ({
    label: serviceLabel(service, t),
    amount: service.amount != null ? formatMoney(service.amount, valuation?.currency ?? "EUR", locale) : "—",
    note: `${t(`workspace.services.${service.treatment}`)} · ${reasonText(service, valuation, t)}`,
  }));
}

function serviceLabel(service: ServiceValue, t: Translate): string {
  return service.description ?? t("workspace.services.title");
}

function reasonText(service: ServiceValue, valuation: Valuation | null | undefined, t: Translate): string {
  return t(`workspace.services.reason.${service.reason}`, { incoterm: valuation?.incoterm ?? "" });
}
