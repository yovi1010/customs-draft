import {
  TraceForbidden,
  useAttributionReport,
  type AttributionCount,
  type ErrorCategory,
} from "../api/debug";
import { formatDate, formatNumber } from "../format";
import { useLocale, useT } from "../i18n/i18n";
import { Banner } from "../ui/Banner";
import { ListRow } from "../ui/ListRow";
import styles from "./DebugPage.module.css";

export const CATEGORIES: readonly ErrorCategory[] = [
  "extraction",
  "possibly_ocr",
  "hallucination",
  "precedence",
  "suggestion",
  "missing_data",
];

export type VersionRow = {
  version: string | null;
  counts: Record<ErrorCategory, number>;
  total: number;
};

/** One row per extractor version, one count per category (ARCHITECTURE.md §10.2). */
export function byVersion(counts: readonly AttributionCount[]): VersionRow[] {
  const rows = new Map<string | null, VersionRow>();
  for (const count of counts) {
    const version = count.extractor_version ?? null;
    const row = rows.get(version) ?? {
      version,
      counts: Object.fromEntries(CATEGORIES.map((c) => [c, 0])) as Record<
        ErrorCategory,
        number
      >,
      total: 0,
    };
    row.counts[count.category] += count.count;
    row.total += count.count;
    rows.set(version, row);
  }
  return [...rows.values()];
}

/** Error attribution over the company's packets: which component to improve. Admin only. */
export function AttributionPage() {
  const t = useT();
  const { locale } = useLocale();
  const report = useAttributionReport();

  if (report.error instanceof TraceForbidden)
    return <Banner kind="blocker">{t("debug.forbidden")}</Banner>;
  if (report.isError)
    return <Banner kind="blocker">{t("debug.attribution.failed")}</Banner>;
  if (!report.data) return <p className={styles.muted}>{t("debug.loading")}</p>;
  const rows = byVersion(report.data.counts);

  return (
    <div className={styles.report}>
      <h2 className={styles.title}>{t("debug.attribution.reportTitle")}</h2>
      <p className={styles.muted}>
        {t("debug.attribution.summary", {
          packets: report.data.packets,
          corrected: report.data.corrected.length,
          corrections: report.data.corrections,
        })}
      </p>
      {rows.length > 0 && (
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">{t("debug.attribution.version")}</th>
              {CATEGORIES.map((c) => (
                <th key={c} scope="col" className={styles.number}>
                  {t(`debug.category.${c}`)}
                </th>
              ))}
              <th scope="col" className={styles.number}>
                {t("debug.attribution.total")}
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.version ?? ""}>
                <th scope="row">
                  {row.version ? (
                    <code>{row.version}</code>
                  ) : (
                    t("debug.attribution.noVersion")
                  )}
                </th>
                {CATEGORIES.map((c) => (
                  <td key={c} className={styles.number}>
                    {formatNumber(row.counts[c], locale)}
                  </td>
                ))}
                <td className={styles.number}>
                  {formatNumber(row.total, locale)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p className={styles.muted}>{t("debug.attribution.legend")}</p>
      <h3 className={styles.subtitle}>{t("debug.attribution.packets")}</h3>
      {report.data.corrected.length === 0 && (
        <p className={styles.muted}>{t("debug.attribution.none")}</p>
      )}
      {report.data.corrected.map(({ packet, corrections }) => (
        <ListRow
          key={packet.packet_id}
          to={`/debug/packets/${encodeURIComponent(packet.packet_id)}`}
          title={packet.name}
          meta={formatDate(packet.created_at.slice(0, 10), locale)}
          status={t("debug.attribution.corrections", { count: corrections })}
        />
      ))}
    </div>
  );
}
