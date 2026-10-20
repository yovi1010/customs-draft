import { Eye } from "lucide-react";
import { Button } from "./Button";
import { DocumentChip, type DocumentState } from "./DocumentChip";
import styles from "./DocumentList.module.css";

export type DocumentListItem = {
  id: string;
  docType: string;
  firstPage: number;
  lastPage: number;
  state: DocumentState;
  /** The file it was cut from. */
  filename: string;
  /** Its part in the draft, already translated: "goods lines from here", "earlier purchase". */
  role?: string;
};

/**
 * The packet's documents in a Popover from the packet bar (DESIGN.md §6 DocumentList): one
 * row per document with its DocumentChip (type, pages, state, change type), the file and
 * its role as a muted line, and "Open", which shows it large in the DocumentDialog.
 */
export function DocumentList({
  items,
  docTypes,
  openLabel,
  onChangeType,
  onOpen,
}: {
  items: readonly DocumentListItem[];
  docTypes: readonly string[];
  openLabel: string;
  onChangeType?: (id: string, docType: string) => void;
  onOpen: (id: string) => void;
}) {
  return (
    <ul className={styles.list}>
      {items.map((item) => (
        <li key={item.id} className={styles.row}>
          <div className={styles.main}>
            <DocumentChip
              docType={item.docType}
              firstPage={item.firstPage}
              lastPage={item.lastPage}
              state={item.state}
              docTypes={docTypes}
              {...(onChangeType ? { onChangeType: (type: string) => onChangeType(item.id, type) } : {})}
            />
            <span className={styles.meta}>
              {item.filename}
              {item.role && <span className={styles.role}> · {item.role}</span>}
            </span>
          </div>
          <Button size="sm" variant="secondary" icon={Eye} onClick={() => onOpen(item.id)}>
            {openLabel}
          </Button>
        </li>
      ))}
    </ul>
  );
}
