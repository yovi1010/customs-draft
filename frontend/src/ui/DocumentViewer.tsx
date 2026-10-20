import { ChevronLeft, ChevronRight, Maximize2, Minus, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useT } from "../i18n/i18n";
import { Button } from "./Button";
import { cx } from "./cx";
import styles from "./DocumentViewer.module.css";
import { svgPoints, type Point } from "./evidenceGeometry";
import type { LoadedFile } from "./pdfLoader";

/** PDF.js is large: load it only when a page is first shown. */
const loadFile = async (url: string) => (await import("./pdfLoader")).loadFile(url);

export type ViewerSource = { url: string; page: number; polygon: readonly Point[] };
/** A layout line drawn over its page (the debug view), toned by OCR confidence. */
export type ViewerRegion = {
  id: string;
  page: number;
  polygon: readonly Point[];
  tone: "exact" | "high" | "medium" | "low";
  selected?: boolean;
};

const ZOOMS = ["zoom100", "zoom150", "zoom200"] as const;

/**
 * The source page with the evidence highlighted (DESIGN.md §6): fitted to width, page
 * navigation and zoom, the polygon drawn with the evidence tokens and scrolled into view.
 * Give it a new `key` for a different file.
 */
export function DocumentViewer({
  source,
  label,
  regions = [],
  onSelectRegion,
  onExpand,
  fill = false,
}: {
  source: ViewerSource;
  label: string;
  regions?: readonly ViewerRegion[];
  onSelectRegion?: (id: string) => void;
  /** Open the page large (DocumentDialog): a toolbar button, and a click on the page. */
  onExpand?: () => void;
  /** Fill the parent's height (inside the DocumentDialog) instead of a fixed frame. */
  fill?: boolean;
}) {
  const t = useT();
  const [file, setFile] = useState<LoadedFile | null>(null);
  const [failed, setFailed] = useState(false);
  const [page, setPage] = useState(source.page);
  const [zoom, setZoom] = useState(0);
  const [rotation, setRotation] = useState(0);
  const [rendered, setRendered] = useState(false);
  const canvas = useRef<HTMLCanvasElement>(null);
  const highlight = useRef<SVGPolygonElement>(null);
  const scroller = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let open: LoadedFile | null = null;
    let cancelled = false;
    loadFile(source.url).then(
      (loaded) => {
        open = loaded;
        if (cancelled) loaded.close();
        else setFile(loaded);
      },
      () => {
        if (!cancelled) setFailed(true);
      },
    );
    return () => {
      cancelled = true;
      open?.close();
    };
  }, [source.url]);

  useEffect(() => {
    if (file?.kind !== "pdf" || !canvas.current) return;
    let current = true;
    file.render(page, canvas.current).then(
      (pageRotation) => {
        if (!current) return;
        setRotation(pageRotation);
        setRendered(true);
      },
      () => setFailed(true),
    );
    return () => {
      current = false;
      setRendered(false);
    };
  }, [file, page]);

  const ready = file?.kind === "image" || rendered;
  const onEvidencePage = page === source.page && source.polygon.length > 0;
  useEffect(() => {
    // Centre the highlight inside the viewer only; never scroll the page or pane around it.
    const frame = scroller.current;
    const target = highlight.current;
    if (!ready || !onEvidencePage || !frame || !target) return;
    const box = target.getBoundingClientRect();
    const view = frame.getBoundingClientRect();
    frame.scrollTop += box.top - view.top - (view.height - box.height) / 2;
    frame.scrollLeft += box.left - view.left - (view.width - box.width) / 2;
  }, [ready, onEvidencePage, zoom]);

  const pages = file?.kind === "pdf" ? file.pageCount : 1;
  if (failed) return <p className={styles.note}>{t("viewer.failed")}</p>;

  return (
    <figure className={cx(styles.viewer, fill && styles.fill)} aria-label={label} aria-busy={!ready}>
      <div className={styles.toolbar}>
        <Button
          size="sm"
          variant="ghost"
          icon={ChevronLeft}
          aria-label={t("viewer.previousPage")}
          disabled={page <= 1}
          onClick={() => setPage(page - 1)}
        />
        <span className={styles.pageLabel}>{t("viewer.pageOf", { page, pages })}</span>
        <Button
          size="sm"
          variant="ghost"
          icon={ChevronRight}
          aria-label={t("viewer.nextPage")}
          disabled={page >= pages}
          onClick={() => setPage(page + 1)}
        />
        <span className={styles.spacer} />
        <Button
          size="sm"
          variant="ghost"
          icon={Minus}
          aria-label={t("viewer.zoomOut")}
          disabled={zoom === 0}
          onClick={() => setZoom(zoom - 1)}
        />
        <Button
          size="sm"
          variant="ghost"
          icon={Plus}
          aria-label={t("viewer.zoomIn")}
          disabled={zoom === ZOOMS.length - 1}
          onClick={() => setZoom(zoom + 1)}
        />
        {onExpand && (
          <Button size="sm" variant="secondary" icon={Maximize2} onClick={onExpand}>
            {t("viewer.expand")}
          </Button>
        )}
      </div>
      <div
        ref={scroller}
        className={cx(styles.scroller, onExpand && styles.expandable)}
        onClick={onExpand}
      >
        <div className={cx(styles.page, styles[ZOOMS[zoom] ?? "zoom100"])}>
          {file?.kind === "image" ? (
            <img className={styles.image} src={file.url} alt={label} />
          ) : (
            <canvas ref={canvas} className={styles.canvas} role="img" aria-label={label} />
          )}
          {!ready && <div className={styles.skeleton} />}
          {ready && regions.some((r) => r.page === page) && (
            <svg
              className={cx(styles.overlay, styles.regions)}
              viewBox="0 0 1 1"
              preserveAspectRatio="none"
              aria-hidden
              data-testid="regions"
            >
              {regions
                .filter((r) => r.page === page && r.polygon.length > 0)
                .map((r) => (
                  <polygon
                    key={r.id}
                    className={cx(styles.region, styles[r.tone], r.selected && styles.selected)}
                    points={svgPoints(r.polygon, rotation)}
                    onClick={() => onSelectRegion?.(r.id)}
                  />
                ))}
            </svg>
          )}
          {ready && onEvidencePage && (
            <svg
              className={styles.overlay}
              viewBox="0 0 1 1"
              preserveAspectRatio="none"
              aria-hidden
              data-testid="evidence"
            >
              <polygon
                ref={highlight}
                className={styles.evidence}
                points={svgPoints(source.polygon, rotation)}
              />
            </svg>
          )}
        </div>
      </div>
      {source.polygon.length === 0 && regions.length === 0 && (
        <figcaption className={styles.note}>{t("viewer.noGeometry")}</figcaption>
      )}
    </figure>
  );
}
