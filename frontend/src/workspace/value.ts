import type { components } from "../api/generated/schema";
import type { PacketView } from "../api/packets";
import { formatDate, formatMoney, formatNumber, formatPercent, NBSP, type Locale } from "../format";
import type { MessageValues, MessageKey } from "../i18n/i18n";
import type { LedgerRow } from "../ui/ValueLedger";

type Valuation = components["schemas"]["Valuation"];
type LineDuty = components["schemas"]["LineDuty"];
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
      amount: formatMoney(line.item_price, valuation.invoice_currency, locale),
    },
  ];
  if (valuation.invoice_currency !== national && valuation.rate) {
    rows.push({
      label: t("workspace.value.rate"),
      amount: `1${NBSP}${national} = ${formatNumber(valuation.rate.per_eur, locale)}${NBSP}${valuation.invoice_currency}`,
      ...(valuation.rate.published_on && {
        note: t("workspace.value.rateSource", { date: formatDate(valuation.rate.published_on, locale) }),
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
