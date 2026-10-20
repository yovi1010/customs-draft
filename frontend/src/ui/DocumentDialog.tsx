import { Dialog } from "./Dialog";
import { DocumentViewer, type ViewerSource } from "./DocumentViewer";

/**
 * A document page read large, in the middle of the screen (DESIGN.md §6 DocumentDialog):
 * the wide Dialog with the DocumentViewer filling it, the evidence highlighted as in the
 * inspector. Escape or × closes it.
 */
export function DocumentDialog({
  title,
  source,
  label,
  open,
  onClose,
}: {
  title: string;
  source: ViewerSource;
  label: string;
  open: boolean;
  onClose: () => void;
}) {
  return (
    <Dialog title={title} open={open} onClose={onClose} wide>
      <DocumentViewer key={`${source.url}#${source.page}`} source={source} label={label} fill />
    </Dialog>
  );
}
