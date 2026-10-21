import type { ReactNode } from "react";
import { cx } from "./cx";
import styles from "./GoodsTable.module.css";

/**
 * `note`: a line under the label, muted ("from packing list"), or with `attention` in the
 * attention colours with a dot ("5 missing"), when the whole column needs input.
 */
export type GoodsColumn = {
  key: string;
  label: string;
  numeric?: boolean;
  /** The description: takes about a third of the width and wraps; the rest stay on one line. */
  wide?: boolean;
  note?: string;
  attention?: boolean;
};
export type GoodsRow = { key: string; cells: Record<string, ReactNode> };

/**
 * The draft's goods table (DESIGN.md §5): sticky header, numbers right-aligned, a wide wrapping
 * description column, larger cell text; it scrolls inside only when the pane is too narrow.
 */
export function GoodsTable({
  columns,
  rows,
  empty,
  loadingRows = 0,
}: {
  columns: readonly GoodsColumn[];
  rows: readonly GoodsRow[];
  empty: string;
  /** While documents are read and no line exists yet: this many skeleton rows. */
  loadingRows?: number;
}) {
  return (
    <div className={styles.scroller}>
      <table className={styles.table}>
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={cx(column.numeric && styles.numeric, column.wide && styles.wide)}
              >
                {column.label}
                {column.note && (
                  <span className={cx(styles.note, column.attention && styles.attention)}>
                    {column.attention && <span aria-hidden className={styles.dot} />}
                    {column.note}
                  </span>
                )}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && loadingRows > 0 ? (
            Array.from({ length: loadingRows }, (_, index) => (
              <tr key={`loading-${index}`} aria-busy="true">
                {columns.map((column) => (
                  <td key={column.key}>
                    <span className={styles.skeleton} />
                  </td>
                ))}
              </tr>
            ))
          ) : rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className={styles.empty}>
                {empty}
              </td>
            </tr>
          ) : (
            rows.map((row) => (
              <tr key={row.key}>
                {columns.map((column) => (
                  <td key={column.key} className={cx(column.numeric && styles.numeric)}>
                    {row.cells[column.key]}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}
