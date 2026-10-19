import type { components } from "../api/generated/schema";
import { formatDate, formatNumber } from "../format";
import { useLocale, useT, type MessageKey } from "../i18n/i18n";
import { PreparationSummary, type PreparationSection } from "../ui/PreparationSummary";
import { useDocumentLabel } from "./provenance";

export type Preparation = components["schemas"]["Preparation"];

const COUNTS = ["from_documents", "derived", "suggested", "edited", "missing"] as const;
const STAGES = new Set(["segment", "ocr", "extract", "hs_suggest"]);

/** How this draft was prepared (ARCHITECTURE.md §5.6), atop the attention pane. */
export function PreparationPanel({ preparation }: { preparation: Preparation }) {
  const t = useT();
  const { locale } = useLocale();
  const documentLabel = useDocumentLabel();
  const count = (n: number) => formatNumber(n, locale);
  const pages = (first: number, last: number) =>
    last > first ? t("document.pageRange", { first, last }) : t("document.page", { first });
  const { rate } = preparation;

  const sections: PreparationSection[] = [
    {
      title: t("preparation.documents"),
      rows: preparation.documents.map((d) => ({
        label: documentLabel(d.doc_type),
        note: [t(`preparation.readBy.${d.read_by ?? "pending"}`), d.excluded ? t("preparation.excluded") : null]
          .filter(Boolean)
          .join(" · "),
        value: pages(d.first_page, d.last_page),
      })),
    },
    {
      title: t("preparation.fields"),
      rows: COUNTS.map((kind) => ({
        label: t(`preparation.field.${kind}`),
        value: count(preparation.fields[kind]),
      })),
    },
    {
      title: t("preparation.openItems"),
      rows: [
        { label: t("preparation.openDecisions"), value: count(preparation.open_decisions) },
        { label: t("preparation.openChecks"), value: count(preparation.open_checks) },
      ],
    },
    {
      title: t("preparation.reference"),
      rows: [
        { label: t("preparation.taricDate"), value: formatDate(preparation.taric_date, locale) },
        {
          label: t("preparation.rate"),
          value: rate
            ? [rate.currency, rate.source, rate.published_on && formatDate(rate.published_on, locale)]
                .filter(Boolean)
                .join(" · ")
            : t("preparation.rateNone"),
        },
      ],
    },
    {
      title: t("preparation.versions"),
      rows: [
        ...preparation.models.map((m) => ({
          label: t(`preparation.stage.${STAGES.has(m.stage) ? m.stage : "other"}` as MessageKey),
          value: m.model,
          note: m.provider,
        })),
        ...preparation.extractor_versions.map((version) => ({
          label: t("preparation.extractors"),
          value: version,
        })),
      ],
    },
  ];

  return (
    <PreparationSummary
      title={t("preparation.title")}
      summary={t("workspace.preparation.summary", {
        documents: preparation.documents.length,
        missing: preparation.fields.missing,
      })}
      sections={sections}
    />
  );
}
