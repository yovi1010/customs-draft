import { FileText, LoaderCircle, TriangleAlert } from "lucide-react";
import { isMessageKey, useT } from "../i18n/i18n";
import { cx } from "./cx";
import styles from "./DocumentChip.module.css";

export type DocumentState = "processing" | "ready" | "failed" | "excluded";

export type DocumentChipProps = {
  docType: string;
  firstPage: number;
  lastPage?: number;
  state: DocumentState;
  /** Types offered in the dropdown; changing one appends a SetDocumentType command. */
  docTypes: readonly string[];
  onChangeType?: (docType: string) => void;
};

export function DocumentChip({
  docType,
  firstPage,
  lastPage,
  state,
  docTypes,
  onChangeType,
}: DocumentChipProps) {
  const t = useT();
  const typeLabel = (type: string) => {
    const key = `document.type.${type}`;
    return t(isMessageKey(key) ? key : "document.type.other");
  };
  const pages =
    lastPage !== undefined && lastPage !== firstPage
      ? t("document.pageRange", { first: firstPage, last: lastPage })
      : t("document.page", { first: firstPage });
  const Icon = state === "processing" ? LoaderCircle : state === "failed" ? TriangleAlert : FileText;

  return (
    <span className={cx(styles.chip, styles[state])} data-state={state}>
      <Icon aria-hidden size={16} className={cx(styles.icon, state === "processing" && styles.spin)} />
      <span className={styles.label}>{typeLabel(docType)}</span>
      <span className={styles.pages}>{pages}</span>
      {state === "processing" && <span className={styles.note}>{t("document.state.processing")}</span>}
      {state === "failed" && <span className={styles.note}>{t("document.state.failed")}</span>}
      {state === "excluded" && <span className={styles.note}>{t("document.state.excluded")}</span>}
      <select
        className={styles.select}
        aria-label={t("document.changeType")}
        value={docType}
        disabled={state === "processing" || !onChangeType}
        onChange={(event) => onChangeType?.(event.target.value)}
      >
        {docTypes.map((type) => (
          <option key={type} value={type}>
            {typeLabel(type)}
          </option>
        ))}
      </select>
    </span>
  );
}
