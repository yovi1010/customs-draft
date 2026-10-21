import { Download, FileSearch } from "lucide-react";
import { useState } from "react";
import {
  exportUrl,
  useCompanySettings,
  useExportReadiness,
  useSaveCompanySettings,
  type CompanySettings,
  type ExportGap,
  type ExportKind,
  type ExportReadiness,
} from "../api/exports";
import { useMe } from "../auth/useAuth";
import { isMessageKey, useLocale, useT, type MessageKey } from "../i18n/i18n";
import { Banner } from "../ui/Banner";
import { Button } from "../ui/Button";
import { Dialog } from "../ui/Dialog";
import { TextField } from "../ui/TextField";
import styles from "./ExportDialog.module.css";

const SETTINGS = [
  "sender",
  "sender_code",
  "recipient",
  "recipient_code",
  "lodging_office",
  "declarant_eori",
] as const satisfies readonly (keyof CompanySettings)[];

/**
 * Export (ARCHITECTURE.md §5.3): PDF, Excel and BG415A XML, always. An incomplete XML is
 * never held back: its button says so, an amber note says MISV will reject it until the
 * gaps are filled, and every gap has a way to fix it (a field in the draft, the LRN, or the
 * company's MISV settings, which an admin fills in here).
 */
export function ExportDialog({
  packetId,
  lineKeys,
  open,
  typed,
  onTyped,
  onClose,
  onFix,
  onReview,
}: {
  packetId: string;
  lineKeys: readonly string[];
  open: boolean;
  /** The LRN the user typed, or null until they do: the export then proposes one. */
  typed: string | null;
  onTyped: (lrn: string) => void;
  onClose: () => void;
  onFix: (target: string) => void;
  /** Close the dialog and open the Review XML view (DESIGN.md §5). */
  onReview: () => void;
}) {
  const t = useT();
  const { locale } = useLocale();
  const me = useMe();
  const readiness = useExportReadiness(packetId, typed ?? "", open);
  const lrn = typed ?? readiness.data?.lrn ?? "";
  const admin = me.data?.role === "admin";
  const settings = useCompanySettings(open);
  const save = useSaveCompanySettings();
  const [draft, setDraft] = useState<CompanySettings | null>(null);
  const values = draft ?? settings.data ?? {};

  const download = (kind: ExportKind) => window.location.assign(exportUrl(packetId, kind, locale, lrn));
  const text = (key: string) => (isMessageKey(key) ? t(key) : key);
  const label = (gap: ExportGap) => gapLabel(gap, lineKeys, text, t);

  return (
    <Dialog title={t("export.dialog.title")} open={open} onClose={onClose}>
      <div className={styles.row}>
        <Button icon={Download} onClick={() => download("pdf")}>
          {t("export.dialog.pdf")}
        </Button>
        <Button icon={Download} onClick={() => download("xlsx")}>
          {t("export.dialog.excel")}
        </Button>
      </div>
      {(readiness.data?.open_findings ?? 0) > 0 && (
        <p className={styles.muted}>
          {t("export.dialog.open", { count: readiness.data?.open_findings ?? 0 })}
        </p>
      )}
      <h3 className={styles.subtitle}>{t("export.dialog.xml")}</h3>
      <TextField
        label={t("export.dialog.setting.lrn")}
        value={lrn}
        maxLength={22}
        onChange={(event) => onTyped(event.target.value.trim())}
      />
      <XmlExport
        readiness={readiness.data}
        label={label}
        reason={(gap) => text(`export.dialog.reason.${gap.reason}`)}
        onDownload={() => download("xml")}
        onFix={onFix}
      />
      <div className={styles.row}>
        <Button icon={FileSearch} onClick={onReview}>
          {t("xml.review")}
        </Button>
      </div>
      <h3 className={styles.subtitle}>{t("export.dialog.company")}</h3>
      {!admin && <p className={styles.muted}>{t("export.dialog.adminOnly")}</p>}
      <form
        className={styles.settings}
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(values, { onSuccess: () => setDraft(null) });
        }}
      >
        {SETTINGS.map((name) => (
          <TextField
            key={name}
            label={t(`export.dialog.setting.${name}`)}
            value={values[name] ?? ""}
            disabled={!admin}
            onChange={(event) => setDraft({ ...values, [name]: event.target.value || null })}
          />
        ))}
        {admin && (
          <Button type="submit" disabled={draft === null || save.isPending}>
            {t("export.dialog.save")}
          </Button>
        )}
      </form>
    </Dialog>
  );
}

/**
 * The XML download (DESIGN.md §6 Export dialog). Complete and valid: the dialog's primary
 * action. Otherwise a secondary button whose label says what is wrong, after an amber note
 * (gaps) or an error note (schema check failed with nothing missing), then the gap list.
 */
function XmlExport({
  readiness,
  label,
  reason,
  onDownload,
  onFix,
}: {
  readiness: ExportReadiness | undefined;
  label: (gap: ExportGap) => string;
  reason: (gap: ExportGap) => string;
  onDownload: () => void;
  onFix: (target: string) => void;
}) {
  const t = useT();
  const gaps = readiness?.gaps ?? [];
  const invalid = gaps.length === 0 && (readiness?.xsd_errors.length ?? 0) > 0;
  const complete = readiness?.xml_complete ?? false;
  const button = complete || readiness === undefined
    ? t("export.dialog.xml")
    : invalid
      ? t("export.dialog.xmlInvalid")
      : t("export.dialog.xmlIncomplete", { count: gaps.length });
  return (
    <>
      {gaps.length > 0 && (
        <Banner kind="attention">{t("export.dialog.xmlNeedsInput", { count: gaps.length })}</Banner>
      )}
      {invalid && <Banner kind="blocker">{t("export.dialog.xsdErrors")}</Banner>}
      <div className={styles.row}>
        <Button variant={complete ? "primary" : "secondary"} icon={Download} onClick={onDownload}>
          {button}
        </Button>
      </div>
      {gaps.length > 0 && (
        <ul className={styles.gaps}>
          {gaps.map((gap) => (
            <li key={`${gap.target}:${gap.element}`} className={styles.gap}>
              <span>
                {label(gap)} · {reason(gap)}
              </span>
              {fixable(gap.target) && (
                <Button size="sm" variant="ghost" onClick={() => onFix(gap.target)}>
                  {t("export.dialog.fix")}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function fixable(target: string): boolean {
  return target.startsWith("header.") || target.startsWith("lines[");
}

function gapLabel(
  gap: ExportGap,
  lineKeys: readonly string[],
  text: (key: string) => string,
  t: (key: MessageKey, values?: Record<string, string | number>) => string,
): string {
  const { target } = gap;
  if (target.startsWith("header.")) return text(`field.header.${target.slice(7)}`);
  if (target.startsWith("lines[")) {
    const [key = "", field = ""] = target.slice(6).split("].");
    const line = lineKeys.indexOf(key) + 1;
    return `${text(`field.line.${field}`)} · ${t("export.dialog.line", { n: line })}`;
  }
  if (target.startsWith("export.")) return text(`export.dialog.setting.${target.slice(7)}`);
  return t("export.dialog.noLines");
}
