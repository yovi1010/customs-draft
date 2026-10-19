import { ChevronRight } from "lucide-react";
import styles from "./PreparationSummary.module.css";

export type PreparationRow = {
  label: string;
  /** Already formatted through format.ts and translated. */
  value: string;
  /** A muted second line, e.g. how a document was read. */
  note?: string;
};

export type PreparationSection = { title: string; rows: PreparationRow[] };

export type PreparationSummaryProps = {
  title: string;
  /** One line shown while collapsed, e.g. "3 documents · 2 fields missing". */
  summary: string;
  sections: PreparationSection[];
  defaultOpen?: boolean;
};

/** How this draft was prepared (ARCHITECTURE.md §5.6, DESIGN.md §6): collapsed by default. */
export function PreparationSummary({ title, summary, sections, defaultOpen = false }: PreparationSummaryProps) {
  return (
    <details className={styles.panel} open={defaultOpen}>
      <summary className={styles.summary}>
        <ChevronRight aria-hidden size={16} className={styles.chevron} />
        <span className={styles.heading}>
          <span className={styles.title}>{title}</span>
          <span className={styles.line}>{summary}</span>
        </span>
      </summary>
      <div className={styles.sections}>
        {sections
          .filter((section) => section.rows.length > 0)
          .map((section) => (
            <section key={section.title} aria-label={section.title}>
              <h3 className={styles.sectionTitle}>{section.title}</h3>
              <dl className={styles.rows}>
                {section.rows.map((row, index) => (
                  <div key={`${row.label}-${index}`} className={styles.row}>
                    <dt className={styles.label}>
                      {row.label}
                      {row.note && <span className={styles.note}>{row.note}</span>}
                    </dt>
                    <dd className={styles.value}>{row.value}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ))}
      </div>
    </details>
  );
}
