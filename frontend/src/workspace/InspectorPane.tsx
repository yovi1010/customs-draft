import { X } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode, type Ref } from "react";
import type { CommandRequest, Meta, PacketView } from "../api/packets";
import { useLocale, useT, isMessageKey } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { Kbd } from "../ui/ShortcutList";
import { StatusDot } from "../ui/StatusDot";
import { SuggestionList } from "../ui/SuggestionList";
import { TextField } from "../ui/TextField";
import { ValueLedger } from "../ui/ValueLedger";
import { displayStatus, formatField, fromEditable, specIndex, toEditable, type DraftField } from "./fields";
import { parseTarget, useDocumentLabel } from "./provenance";
import { SourcePanel } from "./SourcePanel";
import { suggestionItems } from "./suggestions";
import { dutyOf, ledgerEmpty, ledgerRows, serviceRows, vatBaseRows } from "./value";
import styles from "./WorkspacePage.module.css";

/** Header fields of the Values tile: selecting one shows the VAT base and the service lines. */
const VALUE_FIELDS = new Set(["invoice_total", "invoice_currency"]);

export type Selection =
  | { kind: "header"; field: string }
  | { kind: "line"; lineKey: string; field: string }
  | { kind: "finding"; findingId: string; field: "" };

/** Field detail: value editor, what each document says, and the rule used (DESIGN.md §6). */
export function InspectorPane({
  view,
  meta,
  selection,
  editRequest,
  onCommand,
  onClose,
}: {
  view: PacketView;
  meta: Meta;
  selection: Selection | null;
  /** Bumped by the E shortcut: focus the value editor. */
  editRequest: number;
  onCommand: (request: CommandRequest) => void;
  /** The × button (and Escape, in queueShortcuts.ts): clear the selection, which closes the pane. */
  onClose: () => void;
}) {
  const t = useT();
  const { locale } = useLocale();
  const editor = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!editRequest) return;
    editor.current?.focus();
    editor.current?.select();
  }, [editRequest]);
  const target = resolve(view, selection);
  // The workspace opens the pane only for a selection that resolves to a field.
  if (!target) return null;
  const specs = specIndex(target.scope === "header" ? meta.header_fields : meta.line_fields);
  const valuation = view.state.draft.valuation;
  const current = target.field?.value ?? null;
  const alternatives =
    target.scope === "line" && target.name === "commodity_code"
      ? suggestionItems(view, target.lineKey, current, t)
      : [];
  const suggestions = alternatives.length ? (
    <SuggestionList
      title={t("workspace.hs.title")}
      items={alternatives}
      useLabel={t("workspace.inspector.useThis")}
      currentLabel={t("workspace.hs.current")}
      onUse={(item) =>
        onCommand({ kind: "SetValue", target: target.path, value: item.key, before: current })
      }
    />
  ) : null;
  const services = serviceRows(valuation, t, locale);
  const ledger =
    target.scope === "line" && target.name === "amount" ? (
      <ValueLedger
        title={t("workspace.value.title")}
        rows={ledgerRows(valuation, target.lineKey, t, locale, dutyOf(view, target.lineKey))}
        empty={ledgerEmpty(valuation, t)}
      />
    ) : target.scope === "header" && VALUE_FIELDS.has(target.name) ? (
      <>
        <ValueLedger
          title={t("workspace.vat.title")}
          rows={vatBaseRows(view.state.draft.vat_base, valuation, t, locale)}
          empty={t("workspace.vat.empty")}
        />
        {services.length > 0 && <ValueLedger title={t("workspace.services.title")} rows={services} />}
      </>
    ) : null;
  return (
    <aside className={styles.inspector} aria-label={t("workspace.inspector.title")}>
      <FieldDetail
        key={target.path}
        path={target.path}
        name={target.name}
        scope={target.scope}
        field={target.field}
        kind={specs.get(target.name)?.kind}
        eucdm={specs.get(target.name)?.eucdm ?? null}
        currency={view.state.draft.header.invoice_currency?.value ?? null}
        packetId={view.packet.packet_id}
        onCommand={onCommand}
        editorRef={editor}
        extra={ledger ?? suggestions}
        close={
          <Button
            size="sm"
            variant="ghost"
            icon={X}
            aria-label={t("workspace.inspector.close")}
            title={t("workspace.inspector.close")}
            onClick={onClose}
          />
        }
      />
    </aside>
  );
}

/** The field a selection points at (a finding points at its first target). */
export function resolve(view: PacketView, selection: Selection | null) {
  if (!selection) return null;
  let place = selection.kind === "finding" ? null : selection;
  if (selection.kind === "finding") {
    const finding = view.state.findings.find((f) => f.finding_id === selection.findingId);
    place = finding ? parseTarget(finding.targets[0] ?? "") : null;
  }
  if (!place) return null;
  if (place.kind === "header") {
    return { scope: "header" as const, name: place.field, path: `header.${place.field}`,
      lineKey: "", field: view.state.draft.header[place.field] };  // prettier-ignore
  }
  const lineKey = place.lineKey;
  const line = view.state.draft.lines.find((l) => l.line_key === lineKey);
  return { scope: "line" as const, name: place.field, path: `lines[${lineKey}].${place.field}`,
    lineKey, field: line?.fields[place.field] };  // prettier-ignore
}

function FieldDetail({
  path, name, scope, field, kind, eucdm, currency, packetId, onCommand, editorRef, extra, close,
}: {
  path: string; name: string; scope: "header" | "line"; field: DraftField | undefined;
  kind: Parameters<typeof formatField>[0]; eucdm: string | null; currency: string | null;
  packetId: string;
  onCommand: (request: CommandRequest) => void;
  editorRef: Ref<HTMLInputElement>;
  /** Shown above the source page, e.g. the value ledger of a line's item price. */
  extra?: ReactNode;
  close: ReactNode;
}) {  // prettier-ignore
  const t = useT();
  const { locale } = useLocale();
  const documentLabel = useDocumentLabel();
  const shown = toEditable(kind, field?.value, locale);
  const [draftValue, setDraftValue] = useState(shown);
  const labelKey = `field.${scope}.${name}`;
  const status = field ? displayStatus(field) : "missing";
  const before = field?.value ?? null;
  const decision = field?.decision;
  const chosenDocument = decision?.candidates?.[0]?.doc_type;

  const save = (event: FormEvent) => {
    event.preventDefault();
    onCommand({ kind: "SetValue", target: path, value: fromEditable(kind, draftValue, locale), before });
  };

  return (
    <div className={styles.detail}>
      <header className={styles.inspectorHeader}>
        <div>
          <h2 className={styles.inspectorTitle}>
            <StatusDot status={status} /> {isMessageKey(labelKey) ? t(labelKey) : name}
          </h2>
          {eucdm && (
            <span className={styles.muted}>{t("workspace.inspector.dataElement", { number: eucdm })}</span>
          )}
        </div>
        {close}
      </header>
      <form className={styles.editor} onSubmit={save}>
        <TextField
          ref={editorRef}
          aria-keyshortcuts="E"
          label={t("workspace.inspector.edit")}
          value={draftValue}
          onChange={(event) => setDraftValue(event.target.value)}
        />
        <Button type="submit" size="sm" disabled={draftValue === shown}>
          {t("workspace.inspector.save")}
        </Button>
      </form>
      <h3 className={styles.paneTitle}>{t("workspace.inspector.candidates")}</h3>
      <ul className={styles.candidates}>
        {(decision?.candidates ?? []).map((candidate, index) => (
          <li key={candidate.observation_ids[0]} className={styles.candidate}>
            <span className={styles.muted}>{documentLabel(candidate.doc_type)}</span>
            <span>{formatField(kind, candidate.value, locale, currency)}</span>
            <span title={index < 3 ? t("workspace.inspector.candidateKey", { key: index + 1 }) : undefined}>
              {index < 3 && <Kbd>{String(index + 1)}</Kbd>}
            </span>
            <Button
              size="sm"
              variant="ghost"
              disabled={candidate.value === field?.value}
              onClick={() =>
                onCommand({
                  kind: "ChooseCandidate",
                  target: path,
                  observation_id: candidate.observation_ids[0] ?? "",
                  before,
                })
              }
            >
              {t("workspace.inspector.useThis")}
            </Button>
          </li>
        ))}
      </ul>
      <p className={styles.muted}>
        {decision?.chosen_by === "user_command"
          ? t("workspace.inspector.rule.user")
          : decision?.chosen_by === "default"
            ? t("workspace.inspector.rule.default")
            : decision?.chosen_by === "derived"
              ? t("workspace.inspector.rule.derived")
              : decision?.chosen_by === "suggestion"
                ? t("workspace.inspector.rule.suggestion")
              : decision?.chosen_by === "company_memory" && chosenDocument
                ? t("workspace.inspector.rule.memory", {
                    printed: decision.candidates?.[0]?.evidence?.printed ?? "",
                    document: documentLabel(chosenDocument),
                  })
              : chosenDocument
                ? t("workspace.inspector.rule.precedence", {
                    document: documentLabel(chosenDocument),
                  })
                : t("workspace.inspector.rule.none")}
      </p>
      {extra}
      <SourcePanel packetId={packetId} candidates={decision?.candidates ?? []} />
    </div>
  );
}
