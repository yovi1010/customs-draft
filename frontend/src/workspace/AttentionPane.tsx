import { Keyboard } from "lucide-react";
import { useEffect, useRef } from "react";
import type { CommandRequest } from "../api/packets";
import { isMessageKey, useT } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { FindingCard, type FindingAction } from "../ui/FindingCard";
import { ShortcutList } from "../ui/ShortcutList";
import type { Finding } from "./fields";
import { PreparationPanel, type Preparation } from "./PreparationPanel";
import styles from "./WorkspacePage.module.css";

/** Findings by impact (DESIGN.md §5). An action is a command template; "Enter value" selects the field. */
export function AttentionPane({
  findings,
  preparation,
  selectedId,
  focusRequest,
  helpOpen,
  onToggleHelp,
  onSelect,
  onCommand,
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
}) {
  const t = useT();
  const text = (key: string, params?: Record<string, string>) =>
    isMessageKey(key) ? t(key, params) : key;
  const headers = useRef(new Map<string, HTMLButtonElement>());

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
          ]}
        />
      )}
      {findings.length === 0 && <p className={styles.muted}>{t("workspace.attention.none")}</p>}
      {findings.map((finding) => {
        const actions: FindingAction[] = finding.actions.map((action) => ({
          label: text(action.label_key),
          onClick: () =>
            action.kind === "SetValue"
              ? onSelect(finding.finding_id)
              : onCommand({
                  kind: action.kind,
                  target: action.target,
                  ...action.payload,
                  ...(action.kind === "AcceptFinding" ? { finding_id: finding.finding_id } : {}),
                }),
        }));
        return (
          <FindingCard
            key={finding.finding_id}
            severity={finding.severity}
            title={text(`${finding.message_key}.title`)}
            body={text(`${finding.message_key}.body`, finding.params ?? {})}
            actions={actions}
            selected={finding.finding_id === selectedId}
            onSelect={() => onSelect(finding.finding_id)}
            headerRef={(node) => {
              if (node) headers.current.set(finding.finding_id, node);
              else headers.current.delete(finding.finding_id);
            }}
          />
        );
      })}
    </aside>
  );
}
