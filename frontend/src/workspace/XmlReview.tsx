import { ArrowLeft, Download } from "lucide-react";
import { useState } from "react";
import {
  exportUrl,
  useCompanySettings,
  useExportReadiness,
  useSaveCompanySettings,
  useXmlPreview,
  type PreviewRow,
  type PreviewSection,
} from "../api/exports";
import type { CommandRequest, PacketView } from "../api/packets";
import { useMe } from "../auth/useAuth";
import { formatCommodityCode } from "../format";
import { isMessageKey, useLocale, useT } from "../i18n/i18n";
import { Banner } from "../ui/Banner";
import { Button } from "../ui/Button";
import { Popover } from "../ui/Popover";
import { ValueEditor } from "../ui/ValueEditor";
import { XmlField } from "../ui/XmlField";
import { XmlSection } from "../ui/XmlSection";
import { fromEditable, toEditable } from "./fields";
import { useDocumentLabel, useProvenance } from "./provenance";
import {
  canEdit,
  editKind,
  fieldAt,
  fieldName,
  MIRRORED,
  rowChip,
  rowLabel,
  type RowContext,
  type Scope,
} from "./xmlRows";
import styles from "./XmlReview.module.css";

/**
 * Review XML (DESIGN.md §5): the BG415A file value by value, in the draft pane's place.
 * Selecting a draft value shows it in the inspector (sources, document evidence); the
 * pencil opens the ValueEditor. Draft values change through SetValue commands, never in
 * the XML; company settings (admins) and the LRN change in place; the rest is read-only.
 */
export function XmlReview({
  view,
  typedLrn,
  revision,
  selectedPath,
  onSelect,
  onOpenDocument,
  onCommand,
  onLrn,
  onBack,
}: {
  view: PacketView;
  /** The LRN the user typed, or null: the export then proposes one. */
  typedLrn: string | null;
  revision: number;
  selectedPath: string | null;
  onSelect: (path: string) => void;
  onOpenDocument: (documentId: string) => void;
  onCommand: (request: CommandRequest) => void;
  onLrn: (lrn: string) => void;
  onBack: () => void;
}) {
  const t = useT();
  const { locale } = useLocale();
  const packetId = view.packet.packet_id;
  const preview = useXmlPreview(packetId, typedLrn ?? "", revision);
  const readiness = useExportReadiness(packetId, typedLrn ?? "", true);
  const admin = useMe().data?.role === "admin";
  const settings = useCompanySettings(true);
  const save = useSaveCompanySettings();
  const provenance = useProvenance();
  const documentLabel = useDocumentLabel();
  const [editing, setEditing] = useState<string | null>(null);
  const lrn = typedLrn ?? readiness.data?.lrn ?? "";
  const gaps = readiness.data?.gaps.length ?? 0;
  const base = { view, locale, t, provenance, documentLabel, lrnTyped: typedLrn !== null, admin };

  const save_ = (row: PreviewRow, text: string) => {
    if (row.source === "lrn") onLrn(text.trim());
    else if (row.source === "company" && settings.data) {
      save.mutate({ ...settings.data, [fieldName(row.path ?? "")]: text.trim() || null });
    } else if (row.path) {
      const before = fieldAt(view, row.path)?.value;
      onCommand({
        kind: "SetValue",
        target: row.path,
        value: fromEditable(editKind(row), text, locale),
        before: before === null || before === undefined ? null : String(before),
      });
    }
    setEditing(null);
  };

  const field = (row: PreviewRow, key: string, scope: Scope, lines: number) => {
    const ctx: RowContext = { ...base, lines };
    const chip = rowChip(row, ctx);
    const label = rowLabel(row, scope, t);
    const editable = canEdit(row, admin);
    const draft = row.source === "draft" && row.path;
    const onChip = draft
      ? () => onSelect(row.path ?? "")
      : row.source === "document" && row.document_id
        ? () => onOpenDocument(row.document_id ?? "")
        : undefined;
    const hintKey = `workspace.editor.hint.${fieldName(row.path ?? "")}`;
    const current = row.source === "draft" ? fieldAt(view, row.path)?.value : row.value;
    return (
      <XmlField
        key={key}
        label={label}
        element={row.element}
        {...(row.note ? { code: row.note } : {})}
        chip={{
          ...chip,
          title: chip.provenance,
          selected: Boolean(draft) && selectedPath === row.path,
          ...(onChip ? { onSelect: onChip } : {}),
        }}
        {...(editable
          ? { editLabel: t("xml.edit", { label }), onEdit: () => setEditing(key) }
          : {})}
        editor={
          editing === key && (
            <Popover label={label} onClose={() => setEditing(null)}>
              <ValueEditor
                label={label}
                {...(isMessageKey(hintKey) ? { hint: t(hintKey) } : {})}
                value={toEditable(editKind(row), current === null || current === undefined ? null : String(current), locale)}
                saveLabel={t("workspace.inspector.save")}
                cancelLabel={t("workspace.editor.cancel")}
                onSave={(text) => save_(row, text)}
                onCancel={() => setEditing(null)}
              />
            </Popover>
          )
        }
      />
    );
  };

  const section = (part: PreviewSection, index: number) => {
    if (part.kind !== "item") {
      const fields = part.rows.map((row, i) => field(row, `${index}:${i}`, "header", 0));
      return <XmlSection key={part.kind} title={t(`xml.section.${part.kind}`)} fields={fields} />;
    }
    const count = part.lines.length;
    const code = part.rows.find((row) => row.label === "commodity_code")?.value;
    const title = [
      t("xml.item.title", { n: part.item_number ?? index, count }),
      ...(code ? [formatCommodityCode(code)] : []),
    ].join(" · ");
    const rows = part.rows
      .map((row, i) => ({ row, i }))
      .filter(({ row }) => count > 1 || !MIRRORED.has(row.label));
    return (
      <XmlSection
        key={`item-${part.item_number ?? index}`}
        title={title}
        meta={t(count > 1 ? "xml.item.combined" : "xml.item.own")}
        fields={rows.map(({ row, i }) => field(row, `${index}:${i}`, "line", count))}
      >
        {part.lines.map((line) => (
          <XmlSection
            key={line.line_key}
            nested
            title={t("xml.line.title", { n: line.number })}
            fields={line.rows.map((row, i) => field(row, `${index}:${line.line_key}:${i}`, "line", 0))}
          />
        ))}
      </XmlSection>
    );
  };

  const complete = readiness.data?.xml_complete ?? false;
  const invalid = gaps === 0 && (readiness.data?.xsd_errors.length ?? 0) > 0;
  const download = complete || !readiness.data
    ? t("export.dialog.xml")
    : invalid
      ? t("export.dialog.xmlInvalid")
      : t("export.dialog.xmlIncomplete", { count: gaps });
  return (
    <div className={styles.review} aria-busy={preview.isFetching}>
      <header className={styles.top}>
        <div className={styles.heading}>
          <h2 className={styles.title}>{t("xml.title")}</h2>
          <span className={styles.muted}>{t("xml.subtitle")}</span>
        </div>
        <div className={styles.actions}>
          <Button variant="ghost" icon={ArrowLeft} onClick={onBack}>
            {t("xml.back")}
          </Button>
          <Button icon={Download} onClick={() => window.location.assign(exportUrl(packetId, "xml", locale, lrn))}>
            {download}
          </Button>
        </div>
      </header>
      {gaps > 0 && <Banner kind="attention">{t("export.dialog.xmlNeedsInput", { count: gaps })}</Banner>}
      {invalid && <Banner kind="blocker">{t("export.dialog.xsdErrors")}</Banner>}
      {preview.isError && <p className={styles.muted}>{t("xml.loadFailed")}</p>}
      {preview.data?.sections.map(section)}
    </div>
  );
}
