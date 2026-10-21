import { useId, type ReactNode } from "react";
import { cx } from "./cx";
import styles from "./XmlSection.module.css";

/**
 * One part of the BG415A file in the Review XML view (DESIGN.md §6 XmlSection): a title
 * with an optional meta line, a grid of XmlFields, then nested sections (the invoice lines
 * of a goods item). `nested` is the smaller variant for a line inside an item.
 */
export function XmlSection({
  title,
  meta,
  nested = false,
  fields,
  children,
}: {
  title: string;
  meta?: string;
  nested?: boolean;
  fields: ReactNode;
  children?: ReactNode;
}) {
  const id = useId();
  return (
    <section className={cx(styles.section, nested && styles.nested)} aria-labelledby={id}>
      <header className={styles.header}>
        {nested ? (
          <h4 id={id} className={styles.title}>
            {title}
          </h4>
        ) : (
          <h3 id={id} className={styles.title}>
            {title}
          </h3>
        )}
        {meta && <span className={styles.meta}>{meta}</span>}
      </header>
      <div className={styles.grid}>{fields}</div>
      {children && <div className={styles.children}>{children}</div>}
    </section>
  );
}
