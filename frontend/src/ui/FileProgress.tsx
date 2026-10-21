import { CircleCheck, CircleX, LoaderCircle, TriangleAlert, type LucideIcon } from "lucide-react";
import { cx } from "./cx";
import styles from "./FileProgress.module.css";

/** "failed": a readable file whose OCR or splitting failed (DOC-04). */
export type FileProgressState = "reading" | "read" | "unreadable" | "failed";
export type FileProgressItem = { name: string; state: FileProgressState; note: string };

const ICONS: Record<FileProgressState, LucideIcon> = {
  reading: LoaderCircle,
  read: CircleCheck,
  unreadable: TriangleAlert,
  failed: CircleX,
};

/**
 * While a packet's files are read (DESIGN.md §6 FileProgress): a summary line ("3 of 11
 * files read") and one row per file with a spinner, a check or a warning, and its note.
 */
export function FileProgress({
  summary,
  files,
}: {
  summary: string;
  files: readonly FileProgressItem[];
}) {
  return (
    <section className={styles.progress} aria-live="polite">
      <p className={styles.summary}>{summary}</p>
      <ul className={styles.files}>
        {files.map((file) => {
          const Icon = ICONS[file.state];
          return (
            <li key={file.name} className={cx(styles.file, styles[file.state])}>
              <Icon
                aria-hidden
                size={16}
                className={cx(styles.icon, file.state === "reading" && styles.spin)}
              />
              <span className={styles.name}>{file.name}</span>
              <span className={styles.note}>{file.note}</span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
