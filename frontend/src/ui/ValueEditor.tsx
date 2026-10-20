import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "./Button";
import { TextField } from "./TextField";
import styles from "./ValueEditor.module.css";

/**
 * Enter one field's value in a Popover (DESIGN.md §6 ValueEditor): the field's name as
 * the label, an optional hint (what is expected), Save and Cancel. Enter saves, Escape
 * cancels (through the Popover).
 */
export function ValueEditor({
  label,
  hint,
  value,
  saveLabel,
  cancelLabel,
  onSave,
  onCancel,
  autoFocus = true,
}: {
  label: string;
  hint?: string;
  value: string;
  saveLabel: string;
  cancelLabel: string;
  onSave: (value: string) => void;
  onCancel: () => void;
  autoFocus?: boolean;
}) {
  const [text, setText] = useState(value);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (autoFocus) input.current?.focus();
  }, [autoFocus]);

  const save = (event: FormEvent) => {
    event.preventDefault();
    if (text.trim()) onSave(text.trim());
  };
  return (
    <form className={styles.editor} onSubmit={save}>
      <TextField ref={input} label={label} value={text} onChange={(e) => setText(e.target.value)} />
      {hint && <p className={styles.hint}>{hint}</p>}
      <div className={styles.actions}>
        <Button type="submit" size="sm" variant="primary" disabled={!text.trim() || text === value}>
          {saveLabel}
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          {cancelLabel}
        </Button>
      </div>
    </form>
  );
}
