import { ChevronDown, FileText } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { useCommand, useMeta, usePacket, usePacketEvents, type PacketView } from "../api/packets";
import { formatMoney, formatNumber } from "../format";
import { isMessageKey, useLocale, useT } from "../i18n/i18n";
import { AttentionRail } from "../ui/AttentionRail";
import { Banner } from "../ui/Banner";
import { Button } from "../ui/Button";
import { DocumentDialog } from "../ui/DocumentDialog";
import { DocumentList, type DocumentListItem } from "../ui/DocumentList";
import { FileProgress, type FileProgressState } from "../ui/FileProgress";
import { GoodsTable, type GoodsColumn } from "../ui/GoodsTable";
import { Popover } from "../ui/Popover";
import { needsInput } from "../ui/status";
import { SummaryTile } from "../ui/SummaryTile";
import { ValueChip } from "../ui/ValueChip";
import { AttentionPane, type EditedField } from "./AttentionPane";
import { ExportDialog } from "./ExportDialog";
import {
  displayStatus,
  formatField,
  fromUsualSource,
  isMono,
  missingInEveryLine,
  openFindings,
  specIndex,
  usualSource,
  type DraftField,
} from "./fields";
import { InspectorPane, resolve, type Selection } from "./InspectorPane";
import { useDocumentLabel, useProvenance } from "./provenance";
import { queueActions } from "./queueActions";
import { useQueueShortcuts } from "./queueShortcuts";
import { XmlReview } from "./XmlReview";
import { dutyAmount, dutyBasis, dutyOf } from "./value";
import styles from "./WorkspacePage.module.css";

const LINE_COLUMNS = [
  ["description", "field.line.description", false],
  ["packages_count", "field.line.packages_count", true],
  ["net_mass_kg", "field.line.net_mass_kg", true],
  ["gross_mass_kg", "field.line.gross_mass_kg", true],
  ["commodity_code", "field.line.commodity_code", false],
  ["origin", "field.line.origin", false],
  ["amount", "field.line.amount", true],
] as const;

const TILES = [
  ["tile.shipment", ["incoterm", "incoterm_place", "country_of_dispatch"]],
  ["tile.parties", ["exporter_name", "importer_name", "importer_eori"]],
  ["tile.values", ["invoice_total", "invoice_currency"]],
  ["tile.packagesAndMass", ["gross_mass_kg", "packages_count", "packages_kind"]],
  ["tile.customsOffice", ["declarant_eori"]],
] as const;

type FieldSelection = Exclude<Selection, { kind: "finding" }>;

const MISSING: DraftField = {
  value: null,
  status: "missing",
  decision: { candidates: [], chosen_by: "no_source", finding_ids: [] },
};

function keyOf(selection: Selection): string {
  if (selection.kind === "line") return `line:${selection.lineKey}:${selection.field}`;
  if (selection.kind === "header") return `header:${selection.field}`;
  return `finding:${selection.findingId}`;
}

function pagesOf(documentId: string): [number, number] {
  const range = documentId.split(":").at(-1) ?? "1-1";
  const [first, last] = range.split("-").map(Number);
  return [first || 1, last || first || 1];
}

export function WorkspacePage() {
  const t = useT();
  const { locale } = useLocale();
  const { packetId = "" } = useParams();
  const packet = usePacket(packetId);
  usePacketEvents(packetId);
  const meta = useMeta();
  const command = useCommand(packetId);
  const provenance = useProvenance();
  const [selection, setSelection] = useState<Selection | null>(null);
  const [exporting, setExporting] = useState(false);
  const [reviewing, setReviewing] = useState(false); // the Review XML view (DESIGN.md §5)
  const [typedLrn, setTypedLrn] = useState<string | null>(null);
  const [helpOpen, setHelpOpen] = useState(false);
  const [focusRequest, setFocusRequest] = useState(0);
  const [editRequest, setEditRequest] = useState(0);
  const [documentsOpen, setDocumentsOpen] = useState(false);
  const [opened, setOpened] = useState<string | null>(null);
  // The value selection for which the user opened the folded attention pane again.
  const [expandedFor, setExpandedFor] = useState<string | null>(null);
  const documentLabel = useDocumentLabel();
  const open = openFindings(packet.data?.state.findings ?? []);
  // Blockers are packet-level and rare: a banner, not a card in the queue (DESIGN.md §4).
  const blocker = open.find((finding) => finding.severity === "blocker");
  const queue = open.filter((finding) => finding.severity !== "blocker");
  useQueueShortcuts(
    Boolean(packet.data) && !exporting && !opened,
    queueActions({
      view: packet.data,
      queue,
      selection,
      helpOpen,
      select: setSelection,
      deselect: () => setSelection(null),
      focusFinding: () => setFocusRequest((n) => n + 1),
      focusEditor: () => setEditRequest((n) => n + 1),
      setHelpOpen,
      onCommand: (request) => command.mutate(request),
    }),
  );

  if (!packet.data || !meta.data) return <main className={styles.loading} aria-busy="true" />;
  const view: PacketView = packet.data;
  const { draft, documents } = view.state;
  const headerSpecs = specIndex(meta.data.header_fields);
  const lineSpecs = specIndex(meta.data.line_fields);
  const currency = draft.header.invoice_currency?.value ?? null;
  const processing = view.packet.status === "processing";
  const failed = view.packet.status === "failed";
  const files = view.files ?? [];
  // Documents read again after a type change (ARCHITECTURE.md §5.2).
  const reading = new Set(view.reading_documents ?? []);
  const fileState = (status: string): FileProgressState =>
    status === "unreadable" || status === "failed"
      ? status
      : status === "read" || !processing
        ? "read"
        : "reading";
  const filenames = new Map(files.map((file) => [file.sha256, file.filename]));
  const shaOf = (documentId: string) => documentId.split(":")[0] ?? "";
  const lineSources = new Set(draft.lines.map((line) => line.source_document_id));
  const documentItems: DocumentListItem[] = documents.map((document) => {
    const [first, last] = pagesOf(document.document_id);
    const role = document.duplicate_of
      ? t("workspace.documents.role.duplicate")
      : document.upstream_of
        ? t("workspace.documents.role.upstream")
        : lineSources.has(document.document_id)
          ? t("workspace.documents.role.lines")
          : undefined;
    return {
      id: document.document_id,
      docType: document.doc_type,
      firstPage: first,
      lastPage: last,
      state: reading.has(document.document_id)
        ? "processing"
        : document.excluded
          ? "excluded"
          : document.error
            ? "failed"
            : "ready",
      filename: filenames.get(shaOf(document.document_id)) ?? "",
      ...(role ? { role } : {}),
    };
  });
  const openedDocument = documents.find((document) => document.document_id === opened);
  const text = (key: string, params?: Record<string, string>) =>
    isMessageKey(key) ? t(key, params) : key;
  const describe = (target: string): EditedField => {
    const place = selectionOf(target);
    const name = place && place.kind !== "finding" ? place.field : target;
    const field =
      place?.kind === "header"
        ? draft.header[place.field]
        : place?.kind === "line"
          ? draft.lines.find((line) => line.line_key === place.lineKey)?.fields[place.field]
          : undefined;
    const value = field?.value;
    const hintKey = `workspace.editor.hint.${name}`;
    const kind = (place?.kind === "line" ? lineSpecs : headerSpecs).get(name)?.kind;
    const candidates = field?.decision.candidates ?? [];
    const differ = new Set(candidates.map((candidate) => candidate.value)).size > 1;
    return {
      ...(kind ? { kind } : {}),
      ...(differ
        ? {
            sources: candidates.map((candidate) => ({
              label: documentLabel(candidate.doc_type),
              value: formatField(kind, candidate.value, locale, currency) ?? "—",
            })),
          }
        : {}),
      label: text(`field.${place?.kind === "line" ? "line" : "header"}.${name}`),
      value: value === null || value === undefined ? null : String(value),
      ...(isMessageKey(hintKey) ? { hint: t(hintKey) } : {}),
    };
  };

  const usual = new Map(
    LINE_COLUMNS.map(([key]) => [key, usualSource(draft.lines.map((line) => line.fields[key]))]),
  );
  const columnMissing = new Set(
    LINE_COLUMNS.filter(([key]) => missingInEveryLine(draft.lines.map((line) => line.fields[key]))).map(([key]) => key),
  );
  const chip = (field: DraftField | undefined, sel: FieldSelection, numeric = false, wrap = false) => {
    const spec = sel.kind === "header" ? headerSpecs.get(sel.field) : lineSpecs.get(sel.field);
    const shown = field ?? MISSING;
    const column = sel.field as (typeof LINE_COLUMNS)[number][0];
    const flagged = sel.kind === "line" && columnMissing.has(column);
    const quiet = flagged || fromUsualSource(field, usual.get(column) ?? null);
    return (
      <ValueChip
        value={formatField(spec?.kind, shown.value, locale, currency)}
        provenance={quiet ? "" : provenance(shown)}
        {...(quiet ? { title: provenance(shown) } : {})}
        flaggedInHeader={flagged}
        status={displayStatus(shown)}
        mono={isMono(spec?.kind)}
        align={numeric ? "end" : "start"}
        size="lg"
        wrap={wrap}
        selected={selection !== null && keyOf(selection) === keyOf(sel)}
        loading={processing && !field?.value}
        onSelect={() => setSelection(sel)}
      />
    );
  };

  const dutyChip = (lineKey: string) => {
    const duty = dutyOf(view, lineKey);
    if (!duty) return "—";
    const sel: FieldSelection = { kind: "line", lineKey, field: "amount" };
    return (
      <ValueChip
        value={dutyAmount(duty, locale)}
        provenance={dutyBasis(duty, t, locale)}
        status="auto"
        align="end"
        size="lg"
        onSelect={() => setSelection(sel)}
      />
    );
  };

  const columns: GoodsColumn[] = [
    { key: "line", label: t("workspace.table.line"), numeric: true },
    ...LINE_COLUMNS.map(([key, label, numeric]) => {
      const source = usual.get(key);
      if (columnMissing.has(key)) {
        const note = t("workspace.table.missingAll", { count: draft.lines.length });
        return { key, label: t(label), numeric, wide: key === "description", note, attention: true };
      }
      const note = source ? t("provenance.fromDocumentType", { document: documentLabel(source) }) : undefined;
      return { key, label: t(label), numeric, wide: key === "description", ...(note ? { note } : {}) };
    }),
    { key: "duty", label: t("workspace.table.duty"), numeric: true },
  ];
  const rows = draft.lines.map((line, index) => ({
    key: line.line_key,
    cells: {
      line: formatField("count", String(index + 1), locale),
      ...Object.fromEntries(
        LINE_COLUMNS.map(([key, , numeric]) => [
          key,
          chip(line.fields[key], { kind: "line", lineKey: line.line_key, field: key }, numeric, key === "description"),
        ]),
      ),
      duty: dutyChip(line.line_key),
    },
  }));

  // The inspector opens with a selection; a selected value folds the attention pane (DESIGN.md §5).
  const inspecting = resolve(view, selection) !== null;
  const railed =
    inspecting && selection !== null && selection.kind !== "finding" && expandedFor !== keyOf(selection);
  const layout = [styles.workspace, inspecting && styles.withInspector, railed && styles.withRail];

  return (
    <div className={layout.filter(Boolean).join(" ")}>
      <header className={styles.packetBar}>
        <Link to="/" className={styles.back}>
          {t("workspace.back")}
        </Link>
        <span className={styles.packetName}>{view.packet.name}</span>
        <div className={styles.documents}>
          <Button
            size="sm"
            variant="secondary"
            icon={FileText}
            aria-expanded={documentsOpen}
            onClick={() => setDocumentsOpen((shown) => !shown)}
          >
            {t("workspace.documents.button", { count: documents.length })}
            <ChevronDown aria-hidden size={16} />
          </Button>
          {documentsOpen && (
            <Popover label={t("workspace.documents.title")} wide onClose={() => setDocumentsOpen(false)}>
              <DocumentList
                items={documentItems}
                docTypes={meta.data.document_types.map((d) => d.doc_type)}
                openLabel={t("workspace.documents.open")}
                onChangeType={(id, docType) =>
                  command.mutate({
                    kind: "SetDocumentType",
                    target: `documents[${id}].type`,
                    doc_type: docType,
                    before: documents.find((d) => d.document_id === id)?.doc_type ?? null,
                  })
                }
                onOpen={(id) => {
                  setOpened(id);
                  setDocumentsOpen(false);
                }}
              />
            </Popover>
          )}
        </div>
        <span className={styles.counts}>
          {t("workspace.status.counts", {
            decisions: open.filter((f) => f.severity === "decision").length,
            checks: open.filter((f) => f.severity === "check").length,
          })}
        </span>
        <Button variant="primary" onClick={() => setExporting(true)}>
          {t("workspace.export")}
        </Button>
      </header>
      <ExportDialog
        packetId={packetId}
        lineKeys={draft.lines.map((line) => line.line_key)}
        open={exporting}
        typed={typedLrn}
        onTyped={setTypedLrn}
        onClose={() => setExporting(false)}
        onReview={() => {
          setReviewing(true);
          setExporting(false);
        }}
        onFix={(target) => {
          const found = selectionOf(target);
          if (found) setSelection(found);
          setExporting(false);
        }}
      />

      {railed && selection ? (
        <div className={styles.railArea}>
          <AttentionRail
            count={formatNumber(queue.length, locale)}
            decisions={queue.some((finding) => finding.severity === "decision")}
            title={t("workspace.attention.title")}
            expandLabel={t("workspace.attention.expand")}
            onExpand={() => setExpandedFor(keyOf(selection))}
          />
        </div>
      ) : (
      <AttentionPane
        findings={queue}
        preparation={view.preparation}
        selectedId={selection?.kind === "finding" ? selection.findingId : null}
        focusRequest={focusRequest}
        helpOpen={helpOpen}
        onToggleHelp={() => setHelpOpen((shown) => !shown)}
        onSelect={(findingId) => setSelection({ kind: "finding", findingId, field: "" })}
        onCommand={(request) => command.mutate(request)}
        describe={describe}
      />
      )}

      <section className={styles.draft} aria-label={view.packet.name}>
        {(processing || reading.size > 0) && <Banner kind="info">{t("workspace.processing")}</Banner>}
        {failed && <Banner kind="blocker">{t("workspace.failed")}</Banner>}
        {processing && files.length > 0 && (
          <FileProgress
            summary={t("workspace.files.summary", {
              read: files.filter((file) => fileState(file.status) !== "reading").length,
              total: files.length,
            })}
            files={files.map((file) => ({
              name: file.filename,
              state: fileState(file.status),
              note: t(`workspace.files.${fileState(file.status)}`),
            }))}
          />
        )}
        {blocker && (
          <Banner kind="blocker">
            {text(`${blocker.message_key}.title`)}. {text(`${blocker.message_key}.body`, blocker.params ?? {})}
          </Banner>
        )}
        {reviewing ? (
          <XmlReview
            view={view}
            typedLrn={typedLrn}
            revision={packet.dataUpdatedAt}
            selectedPath={selection && selection.kind !== "finding" ? targetOf(selection) : null}
            onSelect={(path) => setSelection(selectionOf(path))}
            onOpenDocument={setOpened}
            onCommand={(request) => command.mutate(request)}
            onLrn={setTypedLrn}
            onBack={() => setReviewing(false)}
          />
        ) : (
        <>
        <div className={styles.tiles}>
          {TILES.map(([label, fields]) => {
            const values = fields.map((name) => draft.header[name]);
            const [first, second] = fields;
            return (
              <SummaryTile
                key={label}
                label={t(label)}
                value={formatField(headerSpecs.get(first)?.kind, draft.header[first]?.value, locale, currency) ?? "—"}
                sub={
                  label === "tile.values" && draft.vat_base
                    ? t("tile.values.vatBase", { amount: formatMoney(draft.vat_base.total, draft.vat_base.currency, locale) })
                    : second
                      ? formatField(headerSpecs.get(second)?.kind, draft.header[second]?.value, locale) ?? ""
                      : ""
                }
                attention={values.some((field) => field !== undefined && needsInput(displayStatus(field)))}
                selected={selection?.kind === "header" && (fields as readonly string[]).includes(selection.field)}
                loading={processing && values.every((field) => !field?.value)}
                onOpen={() => setSelection({ kind: "header", field: first })}
              />
            );
          })}
        </div>
        <div className={styles.goodsHeader}>
          <h2 className={styles.paneTitle}>{t("workspace.goods.title", { count: draft.lines.length })}</h2>
          {!inspecting && <span className={styles.muted}>{t("workspace.goods.hint")}</span>}
        </div>
        <GoodsTable
          columns={columns}
          rows={rows}
          empty={t("workspace.empty")}
          loadingRows={processing ? 3 : 0}
        />
        </>
        )}
      </section>

      {inspecting && (
        <InspectorPane
          view={view}
          meta={meta.data}
          selection={selection}
          editRequest={editRequest}
          onCommand={(request) => command.mutate(request)}
          onClose={() => setSelection(null)}
        />
      )}

      {openedDocument && (
        <DocumentDialog
          title={[documentLabel(openedDocument.doc_type), filenames.get(shaOf(openedDocument.document_id))]
            .filter(Boolean)
            .join(" · ")}
          label={documentLabel(openedDocument.doc_type)}
          source={{
            url: `/api/packets/${encodeURIComponent(packetId)}/files/${shaOf(openedDocument.document_id)}`,
            page: pagesOf(openedDocument.document_id)[0],
            polygon: [],
          }}
          open
          onClose={() => setOpened(null)}
        />
      )}

      <footer className={styles.footer}>{t("app.footer.notAFiling")}</footer>
    </div>
  );
}

/** A field selection as its draft path, the inverse of selectionOf. */
function targetOf(selection: FieldSelection): string {
  return selection.kind === "header" ? `header.${selection.field}` : `lines[${selection.lineKey}].${selection.field}`;
}

/** An export gap's target ("header.x", "lines[key].x") as a workspace selection. */
export function selectionOf(target: string): Selection | null {
  if (target.startsWith("header.")) return { kind: "header", field: target.slice(7) };
  if (!target.startsWith("lines[")) return null;
  const [lineKey = "", field = ""] = target.slice(6).split("].");
  return { kind: "line", lineKey, field };
}
