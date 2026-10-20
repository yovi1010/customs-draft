import type { ReactNode } from "react";
import styles from "./DesignPage.module.css";

/** One component state on /design, with its caption. Hover is forced with `design-force-hover`. */
export function Example({ caption, children, hover }: { caption: string; children: ReactNode; hover?: boolean }) {
  return (
    <figure className={styles.example}>
      <div className={hover ? "design-force-hover" : undefined}>{children}</div>
      <figcaption className={styles.caption}>{caption}</figcaption>
    </figure>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={styles.section}>
      <h2 className={styles.sectionTitle}>{title}</h2>
      <div className={styles.examples}>{children}</div>
    </section>
  );
}
