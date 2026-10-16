import { CircleAlert, Info } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "./cx";
import styles from "./Banner.module.css";

/** One-line notice at the top of the workspace (DESIGN.md §6): info, or a rare blocker. */
export function Banner({ kind, children }: { kind: "info" | "blocker"; children: ReactNode }) {
  const Icon = kind === "blocker" ? CircleAlert : Info;
  return (
    <div className={cx(styles.banner, styles[kind])} role={kind === "blocker" ? "alert" : "status"}>
      <Icon aria-hidden size={16} className={styles.icon} />
      <span>{children}</span>
    </div>
  );
}
