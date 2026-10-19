import { useId, type InputHTMLAttributes, type Ref } from "react";
import styles from "./TextField.module.css";
import { cx } from "./cx";

export type TextFieldProps = Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "style" | "className" | "id" | "size"
> & {
  label: string;
  /** Already translated; shown under the field and announced to screen readers. */
  error?: string | undefined;
  ref?: Ref<HTMLInputElement>;
};

/** A labelled form input (login, settings). In-place editing uses the ghost input instead. */
export function TextField({ label, error, ...input }: TextFieldProps) {
  const id = useId();
  const errorId = `${id}-error`;
  return (
    <div className={styles.field}>
      <label className={styles.label} htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        className={cx(styles.input, error && styles.invalid)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        {...input}
      />
      {error && (
        <span id={errorId} className={styles.error} role="alert">
          {error}
        </span>
      )}
    </div>
  );
}
