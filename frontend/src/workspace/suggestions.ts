import type { PacketView } from "../api/packets";
import { commodityCodeDigits, formatCommodityCode } from "../format";
import type { MessageKey, MessageValues } from "../i18n/i18n";
import type { SuggestionItem } from "../ui/SuggestionList";

type Translate = (key: MessageKey, values?: MessageValues) => string;

/** The HS suggestions for a line, as inspector items; the draft's current code is marked. */
export function suggestionItems(
  view: PacketView,
  lineKey: string,
  current: string | null,
  t: Translate,
): SuggestionItem[] {
  const suggestion = (view.state.draft.hs_suggestions ?? []).find((s) => s.line_key === lineKey);
  const digits = commodityCodeDigits(current ?? "");
  return (suggestion?.codes ?? []).map((code) => ({
    key: code.code,
    value: formatCommodityCode(code.code),
    description: code.description,
    reasoning: code.reasoning,
    details: [
      ...(code.sources.length ? [t("workspace.hs.sources", { sources: code.sources.join(", ") })] : []),
      t("workspace.hs.support", { count: code.support }),
    ],
    current: code.code === digits,
  }));
}
