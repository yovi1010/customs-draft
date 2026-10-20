/** The provenance line under a value (DESIGN.md §4): where it came from, in words. */
import { isMessageKey, useT } from "../i18n/i18n";
import { displayStatus, type DraftField } from "./fields";

export function useDocumentLabel(): (docType: string) => string {
  const t = useT();
  return (docType) => {
    const key = `document.type.${docType}`;
    return t(isMessageKey(key) ? key : "document.type.other");
  };
}

export function useProvenance(): (field: DraftField) => string {
  const t = useT();
  const documentLabel = useDocumentLabel();
  return (field) => {
    const candidates = field.decision.candidates ?? [];
    switch (displayStatus(field)) {
      case "edited":
        return t("provenance.editedByYou");
      case "stale":
        return t("provenance.staleEdit", { value: candidates[0]?.value ?? "—" });
      case "missing":
        return t("status.missing");
      case "decision":
        return t("provenance.sourcesDisagree", { count: candidates.length });
      case "check":
        return t(
          field.decision.chosen_by === "suggestion"
            ? "provenance.hsSuggested"
            : field.decision.chosen_by === "company_memory"
              ? "provenance.remembered"
              : "provenance.lowConfidence",
        );
      default:
        return candidates[0]
          ? t("provenance.fromDocumentType", { document: documentLabel(candidates[0].doc_type) })
          : "";
    }
  };
}

/** "header.gross_mass_kg" / "lines[<key>].origin" -> the selection the inspector understands. */
export function parseTarget(
  target: string,
): { kind: "header"; field: string } | { kind: "line"; lineKey: string; field: string } | null {
  if (target.startsWith("header.")) return { kind: "header", field: target.slice("header.".length) };
  if (target.startsWith("lines[")) {
    const close = target.indexOf("]");
    const field = target.slice(close + 2);
    if (close > 6 && target[close + 1] === "." && field) {
      return { kind: "line", lineKey: target.slice(6, close), field };
    }
  }
  return null;
}
