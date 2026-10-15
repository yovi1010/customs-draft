import { useCallback, useRef } from "react";
import { useNavigate } from "react-router";
import { usePackets, useUploadPacket } from "../api/packets";
import { useWindowFileDrop } from "../app/useFileDrop";
import { formatDate } from "../format";
import { isMessageKey, useLocale, useT } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { DropOverlay } from "../ui/DropOverlay";
import { EmptyState } from "../ui/EmptyState";
import { ListRow } from "../ui/ListRow";
import styles from "./InboxPage.module.css";

/** Packets, and the drop zone: dropping files creates a packet and opens it at once (§5.1). */
export function InboxPage() {
  const t = useT();
  const { locale } = useLocale();
  const navigate = useNavigate();
  const packets = usePackets();
  const upload = useUploadPacket();
  const input = useRef<HTMLInputElement>(null);
  const onFiles = useCallback(
    (files: File[]) => {
      if (files.length === 0) return;
      upload.mutate(files, { onSuccess: (packetId) => navigate(`/packets/${packetId}`) });
    },
    [upload, navigate],
  );
  const dragging = useWindowFileDrop(onFiles);
  const choose = <Button onClick={() => input.current?.click()}>{t("inbox.drop.choose")}</Button>;
  const list = packets.data ?? [];

  return (
    <main className={styles.page}>
      <div className={styles.heading}>
        <h1 className={styles.title}>{t("inbox.title")}</h1>
        {list.length > 0 && choose}
      </div>
      {upload.isError && (
        <p className={styles.error} role="alert">
          {t("inbox.upload.failed")}
        </p>
      )}
      {list.length === 0 ? (
        <EmptyState title={t("inbox.empty.title")} body={t("inbox.empty.body")} action={choose} />
      ) : (
        <nav aria-label={t("inbox.list.title")} className={styles.list}>
          {list.map((packet) => {
            const statusKey = `inbox.status.${packet.status}`;
            return (
              <ListRow
                key={packet.packet_id}
                to={`/packets/${packet.packet_id}`}
                title={packet.name}
                meta={formatDate(packet.created_at, locale)}
                status={isMessageKey(statusKey) ? t(statusKey) : packet.status}
                attention={packet.status === "needs_attention"}
              />
            );
          })}
        </nav>
      )}
      <input
        ref={input}
        type="file"
        multiple
        hidden
        accept=".pdf,.jpg,.jpeg,.png"
        data-testid="file-input"
        onChange={(event) => onFiles([...(event.target.files ?? [])])}
      />
      {dragging && <DropOverlay label={t("inbox.drop.overlay")} />}
    </main>
  );
}
