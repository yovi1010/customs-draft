import { useState } from "react";
import type { components } from "../api/generated/schema";
import { useT } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { DocumentDialog } from "../ui/DocumentDialog";
import { DocumentViewer } from "../ui/DocumentViewer";
import { useDocumentLabel } from "./provenance";
import styles from "./WorkspacePage.module.css";

type Candidate = components["schemas"]["Candidate"];

/**
 * Where the value is printed: one tab per candidate source when there are several
 * (DESIGN.md §6), the printed text as the text alternative (§10), and the page with the
 * evidence highlighted.
 */
export function SourcePanel({
  packetId,
  candidates,
}: {
  packetId: string;
  candidates: readonly Candidate[];
}) {
  const t = useT();
  const documentLabel = useDocumentLabel();
  const [active, setActive] = useState(0);
  const [large, setLarge] = useState(false);
  const withEvidence = candidates.filter((candidate) => candidate.evidence);
  const current = withEvidence[Math.min(active, withEvidence.length - 1)];
  const evidence = current?.evidence;
  if (!current || !evidence) return null;

  const url = `/api/packets/${encodeURIComponent(packetId)}/files/${evidence.file_sha256}`;
  const source = { url, page: evidence.page_number, polygon: evidence.polygon };
  const label = t("viewer.label", { document: documentLabel(current.doc_type), page: evidence.page_number });
  return (
    <section className={styles.detail} aria-label={t("workspace.inspector.sources")}>
      {withEvidence.length > 1 && (
        <div role="tablist" aria-label={t("workspace.inspector.sources")} className={styles.tabs}>
          {withEvidence.map((candidate, index) => (
            <Button
              key={candidate.observation_ids[0]}
              size="sm"
              variant={index === active ? "secondary" : "ghost"}
              role="tab"
              aria-selected={index === active}
              onClick={() => setActive(index)}
            >
              {documentLabel(candidate.doc_type)}
            </Button>
          ))}
        </div>
      )}
      <p className={styles.muted}>{t("workspace.inspector.printed", { text: evidence.printed })}</p>
      <DocumentViewer
        key={`${url}#${evidence.page_number}`}
        source={source}
        label={label}
        onExpand={() => setLarge(true)}
      />
      <DocumentDialog
        title={label}
        source={source}
        label={label}
        open={large}
        onClose={() => setLarge(false)}
      />
    </section>
  );
}
