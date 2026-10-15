import type { CommandRequest } from "../api/packets";
import { isMessageKey, useT } from "../i18n/i18n";
import { FindingCard, type FindingAction } from "../ui/FindingCard";
import type { Finding } from "./fields";
import styles from "./WorkspacePage.module.css";

/** Findings by impact (DESIGN.md §5). An action is a command template; "Enter value" selects the field. */
export function AttentionPane({
  findings,
  selectedId,
  onSelect,
  onCommand,
}: {
  findings: readonly Finding[];
  selectedId: string | null;
  onSelect: (findingId: string) => void;
  onCommand: (request: CommandRequest) => void;
}) {
  const t = useT();
  const text = (key: string, params?: Record<string, string>) =>
    isMessageKey(key) ? t(key, params) : key;

  return (
    <aside className={styles.attention} aria-label={t("workspace.attention.title")}>
      <h2 className={styles.paneTitle}>{t("workspace.attention.title")}</h2>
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
          />
        );
      })}
    </aside>
  );
}
