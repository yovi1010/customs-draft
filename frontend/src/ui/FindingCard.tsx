import { CircleAlert, CircleDot, Info, OctagonAlert, type LucideIcon } from "lucide-react";
import type { ReactNode, Ref } from "react";
import { useT } from "../i18n/i18n";
import { Button } from "./Button";
import { cx } from "./cx";
import styles from "./FindingCard.module.css";

export type Severity = "blocker" | "decision" | "check" | "info";

export type FindingAction = { label: string; onClick: () => void };


export type FindingCardProps = {
  severity: Severity;
  /** One line, at most 8 words: the problem. */
  title: string;
  /** What each source says, and which value the draft used and why. */
  body: string;
  /** At most 3 are shown (DESIGN.md §6); the first is the recommended one. */
  actions?: readonly FindingAction[];
  selected?: boolean;
  resolved?: boolean;
  onSelect?: () => void;
  onUndo?: () => void;
  /** The header button, so keyboard navigation (J/K) can move focus to the card. */
  headerRef?: Ref<HTMLButtonElement>;
  /** A Popover anchored to the card, e.g. the value editor of "Enter value". */
  popover?: ReactNode;
};

const ICONS: Record<Severity, LucideIcon> = {
  blocker: OctagonAlert,
  decision: CircleAlert,
  check: CircleDot,
  info: Info,
};

export function FindingCard({
  severity,
  title,
  body,
  actions = [],
  selected = false,
  resolved = false,
  onSelect,
  onUndo,
  headerRef,
  popover,
}: FindingCardProps) {
  const t = useT();
  const Icon = ICONS[severity];
  if (resolved) {
    return (
      <article className={cx(styles.card, styles.resolved)}>
        <Icon aria-hidden size={16} className={styles.icon} />
        <span className={styles.resolvedTitle}>{title}</span>
        <span className={styles.resolvedNote}>{t("workspace.finding.resolved")}</span>
        {onUndo && (
          <Button size="sm" variant="ghost" onClick={onUndo}>
            {t("workspace.finding.undo")}
          </Button>
        )}
      </article>
    );
  }
  return (
    <article className={cx(styles.card, styles[severity], selected && styles.selected)}>
      <button
        ref={headerRef}
        type="button"
        data-finding-header=""
        className={styles.header}
        aria-pressed={selected}
        onClick={onSelect}
      >
        <Icon aria-hidden size={16} className={styles.icon} />
        <span className={styles.severity}>{t(`severity.${severity}`)}</span>
        <span className={styles.title}>{title}</span>
      </button>
      <p className={styles.body}>{body}</p>
      {actions.length > 0 && (
        <div className={styles.actions}>
          {actions.slice(0, 3).map((action) => (
            // Every action is a bordered button, so it reads as one (not as text).
            <Button key={action.label} size="sm" variant="secondary" onClick={action.onClick}>
              {action.label}
            </Button>
          ))}
        </div>
      )}
      {popover}
    </article>
  );
}
