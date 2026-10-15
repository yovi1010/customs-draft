import { Link } from "react-router";
import styles from "./ListRow.module.css";

/** One row in a list of things to open (Inbox packets): title, metadata, status label. */
export function ListRow({ to, title, meta, status, attention = false }: {
  to: string; title: string; meta: string; status: string; attention?: boolean;
}) {  // prettier-ignore
  return (
    <Link to={to} className={styles.row}>
      <span className={styles.title}>{title}</span>
      <span className={styles.meta}>{meta}</span>
      <span className={attention ? styles.attention : styles.status}>{status}</span>
    </Link>
  );
}
