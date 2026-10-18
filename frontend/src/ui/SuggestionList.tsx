import { Button } from "./Button";
import { cx } from "./cx";
import styles from "./SuggestionList.module.css";

export type SuggestionItem = {
  key: string;
  /** Already formatted through format.ts (e.g. a commodity code grouped 4-2-2-2). */
  value: string;
  description: string;
  reasoning: string;
  /** Muted lines: the cited sources, the support count (already translated). */
  details: string[];
  /** The one the draft uses now: highlighted, and its button disabled. */
  current?: boolean;
};

/** Alternatives for a field, best first, each with why and "Use this" (DESIGN.md §6). */
export function SuggestionList({
  title,
  items,
  useLabel,
  currentLabel,
  onUse,
}: {
  title: string;
  items: SuggestionItem[];
  useLabel: string;
  currentLabel: string;
  onUse: (item: SuggestionItem) => void;
}) {
  return (
    <section className={styles.list} aria-label={title}>
      <h3 className={styles.title}>{title}</h3>
      <ol className={styles.items}>
        {items.map((item) => (
          <li key={item.key} className={cx(styles.item, item.current && styles.current)}>
            <div className={styles.head}>
              <span className={styles.value}>{item.value}</span>
              {item.current ? (
                <span className={styles.badge}>{currentLabel}</span>
              ) : (
                <Button size="sm" variant="ghost" onClick={() => onUse(item)}>
                  {useLabel}
                </Button>
              )}
            </div>
            <p className={styles.description}>{item.description}</p>
            <p className={styles.reasoning}>{item.reasoning}</p>
            {item.details.map((detail) => (
              <p key={detail} className={styles.detail}>
                {detail}
              </p>
            ))}
          </li>
        ))}
      </ol>
    </section>
  );
}
