import { Upload } from "lucide-react";
import styles from "./DropOverlay.module.css";

/** Full-window overlay shown while files are dragged over the app (DESIGN.md §5). */
export function DropOverlay({ label, contained = false }: { label: string; contained?: boolean }) {
  return (
    <div className={contained ? styles.contained : styles.overlay} role="status">
      <div className={styles.panel}>
        <Upload aria-hidden size={24} />
        <span>{label}</span>
      </div>
    </div>
  );
}
