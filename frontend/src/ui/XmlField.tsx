import { Pencil } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "./Button";
import { ValueChip, type ValueChipProps } from "./ValueChip";
import styles from "./XmlField.module.css";

/**
 * One value of the BG415A file in the Review XML view (DESIGN.md §6 XmlField): the label
 * with the element's name, then a ValueChip (value and provenance). An editable value has
 * a pencil button; the caller renders the ValueEditor Popover as `editor`, anchored here.
 */
export function XmlField({
  label,
  element,
  code,
  chip,
  editLabel,
  onEdit,
  editor,
}: {
  label: string;
  /** The full BG415A element path; its last part is shown, the whole path on hover. */
  element: string;
  /** A code written beside the value: a document type (N730), an addition (AK). */
  code?: string;
  chip: ValueChipProps;
  /** "Edit Invoice currency"; with onEdit, the field shows its pencil button. */
  editLabel?: string;
  onEdit?: () => void;
  editor?: ReactNode;
}) {
  const name = element.split("/").at(-1) ?? element;
  return (
    <div className={styles.field}>
      <div className={styles.head}>
        <span className={styles.label}>{label}</span>
        {code && <span className={styles.code}>{code}</span>}
        <span className={styles.element} title={element}>
          {name}
        </span>
        {onEdit && editLabel && (
          <Button size="sm" variant="ghost" icon={Pencil} aria-label={editLabel} onClick={onEdit} />
        )}
      </div>
      <ValueChip {...chip} />
      {editor}
    </div>
  );
}
