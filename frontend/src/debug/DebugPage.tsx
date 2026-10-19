import { useMemo, useState } from "react";
import { useParams } from "react-router";
import { TraceForbidden, usePacketTrace, type TraceLine, type TracePage } from "../api/debug";
import { formatNumber } from "../format";
import { useLocale, useT } from "../i18n/i18n";
import { Banner } from "../ui/Banner";
import { Button } from "../ui/Button";
import { DocumentViewer, type ViewerRegion } from "../ui/DocumentViewer";
import { AttributionPanel } from "./AttributionPanel";
import styles from "./DebugPage.module.css";

/** OCR confidence -> region tone; native text-layer lines are exact. */
export function toneOf(line: TraceLine): ViewerRegion["tone"] {
  if (line.confidence == null) return "exact";
  const value = Number(line.confidence);
  if (value >= 0.9) return "high";
  return value >= 0.7 ? "medium" : "low";
}

/** The developer trace view (ARCHITECTURE.md §10.2): OCR lines, observations, raw calls. */
export function DebugPage() {
  const t = useT();
  const { locale } = useLocale();
  const { packetId = "" } = useParams();
  const trace = usePacketTrace(packetId);
  const [fileId, setFileId] = useState<string | null>(null);
  const [lineId, setLineId] = useState<string | null>(null);

  const pages = useMemo(() => trace.data?.pages ?? [], [trace.data]);
  const files = useMemo(() => [...new Map(pages.map((p) => [p.file_id, p])).values()], [pages]);
  const file = files.find((p) => p.file_id === fileId) ?? files[0];
  const filePages = pages.filter((p) => p.file_id === file?.file_id);
  const lines = filePages.flatMap((p) => p.lines.map((line) => ({ page: p.number, line })));
  const selected = lines.find((l) => l.line.line_id === lineId);
  const citing = (trace.data?.observations ?? []).filter((o) =>
    o.line_ids.includes(selected?.line.line_id ?? ""),
  );
  const documentKeys = new Set(citing.map((o) => o.document_id));
  const calls = (trace.data?.calls ?? []).filter(
    (c) => c.document_key != null && documentKeys.has(c.document_key),
  );

  if (trace.error instanceof TraceForbidden) return <Banner kind="blocker">{t("debug.forbidden")}</Banner>;
  if (trace.isError) return <Banner kind="blocker">{t("debug.failed")}</Banner>;
  if (!trace.data) return <p className={styles.muted}>{t("debug.loading")}</p>;

  return (
    <div className={styles.page}>
      <nav className={styles.files} aria-label={t("debug.files")}>
        {files.map((p: TracePage) => (
          <Button
            key={p.file_id}
            size="sm"
            variant={p.file_id === file?.file_id ? "secondary" : "ghost"}
            onClick={() => {
              setFileId(p.file_id);
              setLineId(null);
            }}
          >
            {p.filename}
          </Button>
        ))}
      </nav>
      {file && (
        <DocumentViewer
          key={file.file_id}
          label={file.filename}
          source={{
            url: `/api/packets/${encodeURIComponent(packetId)}/files/${file.file_sha256}`,
            page: selected?.page ?? 1,
            polygon: [],
          }}
          regions={lines.map(({ page, line }) => ({
            id: line.line_id,
            page,
            polygon: line.polygon,
            tone: toneOf(line),
            selected: line.line_id === lineId,
          }))}
          onSelectRegion={setLineId}
        />
      )}
      <aside className={styles.detail} aria-label={t("debug.detail")}>
        <AttributionPanel
          packetId={packetId}
          onSelectLine={(id) => {
            const page = pages.find((p) => p.lines.some((l) => l.line_id === id));
            if (page) setFileId(page.file_id);
            setLineId(id);
          }}
        />
        {selected ? (
          <>
            <h3 className={styles.title}>{selected.line.text}</h3>
            <p className={styles.muted}>
              {selected.line.confidence == null
                ? t("debug.native")
                : t("debug.confidence", {
                    value: formatNumber(Number(selected.line.confidence), locale, 3),
                  })}
            </p>
            <h4 className={styles.subtitle}>{t("debug.observations")}</h4>
            {citing.length === 0 && <p className={styles.muted}>{t("debug.noObservations")}</p>}
            <ul className={styles.list}>
              {citing.map((o) => (
                <li key={o.observation_id}>
                  <code>{o.field_key}</code> {o.raw_value}
                  {o.derived_by && <span className={styles.muted}> ({o.derived_by})</span>}
                </li>
              ))}
            </ul>
            <h4 className={styles.subtitle}>{t("debug.calls")}</h4>
            {calls.map((c) => (
              <details key={c.call_id} className={styles.call}>
                <summary>
                  {t("debug.callSummary", {
                    stage: c.stage ?? "",
                    model: c.model,
                    ms: c.latency_ms,
                    input: c.input_tokens,
                    output: c.output_tokens,
                  })}
                </summary>
                <pre className={styles.output}>{c.output}</pre>
              </details>
            ))}
          </>
        ) : (
          <p className={styles.muted}>{t("debug.selectLine")}</p>
        )}
        <h4 className={styles.subtitle}>{t("debug.lines")}</h4>
        <ul className={styles.lines}>
          {lines.map(({ line }) => (
            <li key={line.line_id}>
              <button
                type="button"
                className={line.line_id === lineId ? styles.lineSelected : styles.line}
                onClick={() => setLineId(line.line_id)}
              >
                {line.text}
              </button>
            </li>
          ))}
        </ul>
      </aside>
    </div>
  );
}
