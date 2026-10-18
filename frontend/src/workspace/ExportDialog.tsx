import { Download } from "lucide-react";
import { useState } from "react";
import {
  exportUrl,
  useCompanySettings,
  useExportReadiness,
  useSaveCompanySettings,
  type CompanySettings,
  type ExportGap,
  type ExportKind,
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
 * Export (ARCHITECTURE.md §5.3): PDF and Excel always; BG415A XML when it is complete and
 * valid, otherwise every gap with a way to fix it (a field in the draft, the LRN, or the
 * company's MISV settings, which an admin fills in here).
 */
export function ExportDialog({
  packetId,
  lineKeys,
  open,
  onClose,
  onFix,
}: {
  packetId: string;
  lineKeys: readonly string[];
  open: boolean;
  onClose: () => void;
  onFix: (target: string) => void;
}) {
  const t = useT();
  const { locale } = useLocale();
  const me = useMe();
  // null until the user types one: the export then proposes an LRN for this packet.
  const [typed, setTyped] = useState<string | null>(null);
  const readiness = useExportReadiness(packetId, typed ?? "", open);
  const lrn = typed ?? readiness.data?.lrn ?? "";
  const admin = me.data?.role === "admin";
  const settings = useCompanySettings(open);
  const save = useSaveCompanySettings();
  const [draft, setDraft] = useState<CompanySettings | null>(null);
  const values = draft ?? settings.data ?? {};

  const download = (kind: ExportKind) => window.location.assign(exportUrl(packetId, kind, locale, lrn));
  const gaps = readiness.data?.gaps ?? [];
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
        onChange={(event) => setTyped(event.target.value.trim())}
      />
      {readiness.data?.xml_available ? (
        <Button variant="primary" icon={Download} onClick={() => download("xml")}>
          {t("export.dialog.xml")}
        </Button>
      ) : (
        <>
          <p className={styles.muted}>{t("export.dialog.xmlGaps", { count: gaps.length })}</p>
          <ul className={styles.gaps}>
            {gaps.map((gap) => (
              <li key={`${gap.target}:${gap.element}`} className={styles.gap}>
                <span>
                  {label(gap)} · {text(`export.dialog.reason.${gap.reason}`)}
                </span>
                {fixable(gap.target) && (
                  <Button size="sm" variant="ghost" onClick={() => onFix(gap.target)}>
                    {t("export.dialog.fix")}
                  </Button>
                )}
              </li>
            ))}
          </ul>
          {(readiness.data?.xsd_errors.length ?? 0) > 0 && (
            <Banner kind="blocker">{t("export.dialog.xsdErrors")}</Banner>
          )}
        </>
      )}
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
