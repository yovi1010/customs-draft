import { useCallback, useRef, useState } from "react";
import { useT } from "../i18n/i18n";
import { useWindowFileDrop } from "../app/useFileDrop";
import { Button } from "../ui/Button";
import { DropOverlay } from "../ui/DropOverlay";
import { EmptyState } from "../ui/EmptyState";
import styles from "./InboxPage.module.css";

/** M0: the empty Inbox and the drop zone. Creating a packet from the drop arrives in M1. */
export function InboxPage() {
  const t = useT();
  const [received, setReceived] = useState<number | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const onFiles = useCallback((files: File[]) => {
    if (files.length > 0) setReceived(files.length);
  }, []);
  const dragging = useWindowFileDrop(onFiles);

  return (
    <main className={styles.page}>
      <h1 className={styles.title}>{t("inbox.title")}</h1>
      <EmptyState
        title={t("inbox.empty.title")}
        body={t("inbox.empty.body")}
        action={<Button onClick={() => input.current?.click()}>{t("inbox.drop.choose")}</Button>}
      />
      <input
        ref={input}
        type="file"
        multiple
        hidden
        accept=".pdf,.jpg,.jpeg,.png"
        data-testid="file-input"
        onChange={(event) => onFiles([...(event.target.files ?? [])])}
      />
      {received !== null && (
        <p className={styles.received} role="status">
          {t("inbox.drop.received", { count: received })}
        </p>
      )}
      {dragging && <DropOverlay label={t("inbox.drop.overlay")} />}
    </main>
  );
}
