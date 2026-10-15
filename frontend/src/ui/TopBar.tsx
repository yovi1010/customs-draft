import type { ReactNode } from "react";
import styles from "./TopBar.module.css";

/** The 48px app bar on --color-chrome (DESIGN.md §5). Actions go on the right. */
export function TopBar({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <header className={styles.bar}>
      <span className={styles.title}>{title}</span>
      <div className={styles.actions}>{children}</div>
    </header>
  );
}
