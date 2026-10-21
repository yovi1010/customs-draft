import { CircleAlert, Info, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { cx } from "./cx";
import styles from "./Banner.module.css";

export type BannerKind = "info" | "attention" | "blocker";

const ICONS = { info: Info, attention: TriangleAlert, blocker: CircleAlert } as const;

/**
 * One-line notice (DESIGN.md §6): info, needs your input (amber, e.g. an incomplete XML in the
 * export dialog), or a rare blocker.
 */
export function Banner({ kind, children }: { kind: BannerKind; children: ReactNode }) {
  const Icon = ICONS[kind];
  return (
    <div className={cx(styles.banner, styles[kind])} role={kind === "blocker" ? "alert" : "status"}>
      <Icon aria-hidden size={16} className={styles.icon} />
      <span>{children}</span>
    </div>
  );
}
