import type { components } from "../api/generated/schema";
import { formatDate, formatMoney, formatNumber, NBSP, type Locale } from "../format";
import type { MessageValues, MessageKey } from "../i18n/i18n";
import type { LedgerRow } from "../ui/ValueLedger";

type Valuation = components["schemas"]["Valuation"];
type Translate = (key: MessageKey, values?: MessageValues) => string;

/** The value ledger of one line (projection step 6), formatted for the inspector. */
export function ledgerRows(
  valuation: Valuation | null | undefined,
  lineKey: string,
  t: Translate,
  locale: Locale,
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
  return rows;
}

/** Why there is no ledger: a currency without a rate, or no value computed at all. */
export function ledgerEmpty(valuation: Valuation | null | undefined, t: Translate): string {
  if (valuation?.missing_rates.length) {
    return t("workspace.value.noRate", { currencies: valuation.missing_rates.join(", ") });
  }
  return t("workspace.value.notComputed");
}
