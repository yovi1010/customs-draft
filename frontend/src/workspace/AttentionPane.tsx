import { Keyboard } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { CommandRequest } from "../api/packets";
import { isMessageKey, useLocale, useT } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { FindingCard, type FindingAction, type FindingSource } from "../ui/FindingCard";
import { Popover } from "../ui/Popover";
import { ValueEditor } from "../ui/ValueEditor";
import { ShortcutList } from "../ui/ShortcutList";
import { fromEditable, toEditable, type Finding, type ValueKind } from "./fields";
import { PreparationPanel, type Preparation } from "./PreparationPanel";
import styles from "./WorkspacePage.module.css";

/** What the value editor of a finding's target shows: the field's name, value and hint. */
export type EditedField = {
  label: string;
  value: string | null;
  hint?: string;
  kind?: ValueKind;
  /** What each document reads, when they disagree (two or more different values). */
  sources?: readonly FindingSource[];
};

/**
 * Findings by impact (DESIGN.md §5). An action is a command template; "Enter value" selects
 * the field and opens the value editor in a Popover on the card.
 */
export function AttentionPane({
  findings,
  preparation,
  selectedId,
  focusRequest,
  helpOpen,
  onToggleHelp,
  onSelect,
  onCommand,
  describe,
}: {
  findings: readonly Finding[];
  preparation: Preparation;
  selectedId: string | null;
  /** Bumped by J/K: move keyboard focus to the selected card. */
  focusRequest: number;
  helpOpen: boolean;
  onToggleHelp: () => void;
  onSelect: (findingId: string) => void;
  onCommand: (request: CommandRequest) => void;
  /** The field a target ("header.x", "lines[key].x") points at. */
  describe: (target: string) => EditedField;
}) {
  const t = useT();
  const { locale } = useLocale();
  const text = (key: string, params?: Record<string, string>) =>
    isMessageKey(key) ? t(key, params) : key;
  // A "field" parameter is a field name: show its label, never the internal key (DESIGN.md §7).
  const labelled = (params: Record<string, string>) => {
    const field = params.field;
    if (!field) return params;
    const key = [`field.header.${field}`, `field.line.${field}`, `field.document.${field}`].find(
      isMessageKey,
    );
    return key ? { ...params, field: t(key) } : params;
  };
  const headers = useRef(new Map<string, HTMLButtonElement>());
  const [editing, setEditing] = useState<{ findingId: string; target: string } | null>(null);

  useEffect(() => {
    if (focusRequest && selectedId) headers.current.get(selectedId)?.focus();
  }, [focusRequest, selectedId]);

  return (
    <aside className={styles.attention} aria-label={t("workspace.attention.title")}>
      <PreparationPanel preparation={preparation} />
      <div className={styles.attentionHeader}>
        <h2 className={styles.paneTitle}>{t("workspace.attention.title")}</h2>
        <Button
          size="sm"
          variant="ghost"
          icon={Keyboard}
          aria-label={t("workspace.shortcuts.show")}
          aria-expanded={helpOpen}
          aria-keyshortcuts="?"
          title={t("workspace.shortcuts.hint")}
          onClick={onToggleHelp}
        />
      </div>
      {helpOpen && (
        <ShortcutList
          title={t("workspace.shortcuts.show")}
          closeLabel={t("workspace.shortcuts.close")}
          onClose={onToggleHelp}
          shortcuts={[
            { keys: ["J", "K"], label: t("workspace.shortcuts.next") },
            { keys: ["1", "2", "3"], label: t("workspace.shortcuts.choose") },
            { keys: ["Enter"], label: t("workspace.shortcuts.accept") },
            { keys: ["E"], label: t("workspace.shortcuts.edit") },
            { keys: ["?"], label: t("workspace.shortcuts.toggle") },
            { keys: ["Esc"], label: t("workspace.shortcuts.closeInspector") },
          ]}
        />
      )}
      {findings.length === 0 && <p className={styles.muted}>{t("workspace.attention.none")}</p>}
      {findings.map((finding) => {
        const actions: FindingAction[] = finding.actions.map((action) => ({
          label: text(action.label_key),
          onClick: () => {
            // A SetValue that carries its value (e.g. "Use suggested code") is one click.
            if (action.kind === "SetValue" && !action.payload?.value) {
              onSelect(finding.finding_id);
              setEditing({ findingId: finding.finding_id, target: action.target });
              return;
            }
            onCommand({
                  kind: action.kind,
                  target: action.target,
                  ...action.payload,
                  ...(action.kind === "SetValue" ? { before: describe(action.target).value } : {}),
                  ...(action.kind === "AcceptFinding" ? { finding_id: finding.finding_id } : {}),
                });
          },
        }));
        const edited = editing?.findingId === finding.finding_id ? describe(editing.target) : null;
        const sources = finding.targets[0] ? (describe(finding.targets[0]).sources ?? []) : [];
        return (
          <FindingCard
            key={finding.finding_id}
            severity={finding.severity}
            title={text(`${finding.message_key}.title`)}
            body={text(`${finding.message_key}.body`, labelled(finding.params ?? {}))}
            sources={sources}
            actions={actions}
            selected={finding.finding_id === selectedId}
            onSelect={() => onSelect(finding.finding_id)}
            headerRef={(node) => {
              if (node) headers.current.set(finding.finding_id, node);
              else headers.current.delete(finding.finding_id);
            }}
            popover={
              editing && edited ? (
                <Popover label={edited.label} align="stretch" onClose={() => setEditing(null)}>
                  <ValueEditor
                    label={edited.label}
                    {...(edited.hint ? { hint: edited.hint } : {})}
                    value={toEditable(edited.kind, edited.value, locale)}
                    saveLabel={t("workspace.inspector.save")}
                    cancelLabel={t("workspace.editor.cancel")}
                    onCancel={() => setEditing(null)}
                    onSave={(value) => {
                      onCommand({
                        kind: "SetValue",
                        target: editing.target,
                        value: fromEditable(edited.kind, value, locale),
                        before: edited.value,
                      });
                      setEditing(null);
                    }}
                  />
                </Popover>
              ) : null
            }
          />
        );
      })}
    </aside>
  );
}
