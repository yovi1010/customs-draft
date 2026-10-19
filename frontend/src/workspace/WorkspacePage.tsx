import { useState } from "react";
import { Link, useParams } from "react-router";
import { useCommand, useMeta, usePacket, usePacketEvents, type PacketView } from "../api/packets";
import { formatMoney } from "../format";
import { isMessageKey, useLocale, useT } from "../i18n/i18n";
import { Banner } from "../ui/Banner";
import { Button } from "../ui/Button";
import { DocumentChip } from "../ui/DocumentChip";
import { GoodsTable, type GoodsColumn } from "../ui/GoodsTable";
import { needsInput } from "../ui/status";
import { SummaryTile } from "../ui/SummaryTile";
import { ValueChip } from "../ui/ValueChip";
import { AttentionPane } from "./AttentionPane";
import { ExportDialog } from "./ExportDialog";
import { displayStatus, formatField, isMono, openFindings, specIndex, type DraftField } from "./fields";
import { InspectorPane, type Selection } from "./InspectorPane";
import { useProvenance } from "./provenance";
import { queueActions } from "./queueActions";
import { useQueueShortcuts } from "./queueShortcuts";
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
  const [helpOpen, setHelpOpen] = useState(false);
  const [focusRequest, setFocusRequest] = useState(0);
  const [editRequest, setEditRequest] = useState(0);
  const open = openFindings(packet.data?.state.findings ?? []);
  // Blockers are packet-level and rare: a banner, not a card in the queue (DESIGN.md §4).
  const blocker = open.find((finding) => finding.severity === "blocker");
  const queue = open.filter((finding) => finding.severity !== "blocker");
  useQueueShortcuts(
    Boolean(packet.data) && !exporting,
    queueActions({
      view: packet.data,
      queue,
      selection,
      helpOpen,
      select: setSelection,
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
  const text = (key: string, params?: Record<string, string>) =>
    isMessageKey(key) ? t(key, params) : key;

  const chip = (field: DraftField | undefined, sel: FieldSelection) => {
    const spec = sel.kind === "header" ? headerSpecs.get(sel.field) : lineSpecs.get(sel.field);
    const shown = field ?? MISSING;
    return (
      <ValueChip
        value={formatField(spec?.kind, shown.value, locale, currency)}
        provenance={provenance(shown)}
        status={displayStatus(shown)}
        mono={isMono(spec?.kind)}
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
        onSelect={() => setSelection(sel)}
      />
    );
  };

  const columns: GoodsColumn[] = [
    { key: "line", label: t("workspace.table.line"), numeric: true },
    ...LINE_COLUMNS.map(([key, label, numeric]) => ({ key, label: t(label), numeric })),
    { key: "duty", label: t("workspace.table.duty"), numeric: true },
  ];
  const rows = draft.lines.map((line, index) => ({
    key: line.line_key,
    cells: {
      line: formatField("count", String(index + 1), locale),
      ...Object.fromEntries(
        LINE_COLUMNS.map(([key]) => [
          key,
          chip(line.fields[key], { kind: "line", lineKey: line.line_key, field: key }),
        ]),
      ),
      duty: dutyChip(line.line_key),
    },
  }));

  return (
    <div className={styles.workspace}>
      <header className={styles.packetBar}>
        <Link to="/" className={styles.back}>
          {t("workspace.back")}
        </Link>
        <span className={styles.packetName}>{view.packet.name}</span>
        <div className={styles.documents}>
          {documents.map((document) => {
            const [first, last] = pagesOf(document.document_id);
            return (
              <DocumentChip
                key={document.document_id}
                docType={document.doc_type}
                firstPage={first}
                lastPage={last}
                state={document.excluded ? "excluded" : "ready"}
                docTypes={meta.data.document_types.map((d) => d.doc_type)}
                onChangeType={(docType) =>
                  command.mutate({
                    kind: "SetDocumentType",
                    target: `documents[${document.document_id}].type`,
                    doc_type: docType,
                    before: document.doc_type,
                  })
                }
              />
            );
          })}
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
        onClose={() => setExporting(false)}
        onFix={(target) => {
          const found = selectionOf(target);
          if (found) setSelection(found);
          setExporting(false);
        }}
      />

      <AttentionPane
        findings={queue}
        preparation={view.preparation}
        selectedId={selection?.kind === "finding" ? selection.findingId : null}
        focusRequest={focusRequest}
        helpOpen={helpOpen}
        onToggleHelp={() => setHelpOpen((shown) => !shown)}
        onSelect={(findingId) => setSelection({ kind: "finding", findingId, field: "" })}
        onCommand={(request) => command.mutate(request)}
      />

      <section className={styles.draft} aria-label={view.packet.name}>
        {processing && <Banner kind="info">{t("workspace.processing")}</Banner>}
        {blocker && (
          <Banner kind="blocker">
            {text(`${blocker.message_key}.title`)}. {text(`${blocker.message_key}.body`, blocker.params ?? {})}
          </Banner>
        )}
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
                onOpen={() => setSelection({ kind: "header", field: first })}
              />
            );
          })}
        </div>
        <GoodsTable columns={columns} rows={rows} empty={t("workspace.empty")} />
      </section>

      <InspectorPane
        view={view}
        meta={meta.data}
        selection={selection}
        editRequest={editRequest}
        onCommand={(request) => command.mutate(request)}
      />

      <footer className={styles.footer}>{t("app.footer.notAFiling")}</footer>
    </div>
  );
}

/** An export gap's target ("header.x", "lines[key].x") as a workspace selection. */
export function selectionOf(target: string): Selection | null {
  if (target.startsWith("header.")) return { kind: "header", field: target.slice(7) };
  if (!target.startsWith("lines[")) return null;
  const [lineKey = "", field = ""] = target.slice(6).split("].");
  return { kind: "line", lineKey, field };
}
