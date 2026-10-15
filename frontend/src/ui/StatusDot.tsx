import { useT } from "../i18n/i18n";
import a11y from "./a11y.module.css";
import { cx } from "./cx";
import type { FieldDisplayStatus } from "./status";
import styles from "./StatusDot.module.css";

/** 8px status dot, always paired with text: visible next to it, or read by screen readers. */
export function StatusDot({ status }: { status: FieldDisplayStatus }) {
  const t = useT();
  return (
    <span className={styles.wrapper} data-status={status}>
      {status !== "auto" && <span aria-hidden className={cx(styles.dot, styles[status])} />}
      <span className={a11y.srOnly}>{t(`status.${status}`)}</span>
    </span>
  );
}
