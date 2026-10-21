/**
 * /design: every shared component in every state (DESIGN.md §2). Switch the language at
 * the top to see both catalogues. Hover states are forced with `design-force-hover`.
 */
import { Download, Trash2 } from "lucide-react";
import {
  formatCommodityCode,
  formatDate,
  formatMass,
  formatMoney,
  formatNumber,
  formatPercent,
  formatQuantity,
  LOCALES,
} from "../format";
import { useLocale, useT, type MessageKey } from "../i18n/i18n";
import { Banner } from "../ui/Banner";
import { Button, type ButtonVariant } from "../ui/Button";
import { DocumentChip, type DocumentState } from "../ui/DocumentChip";
import { Dialog } from "../ui/Dialog";
import { DocumentViewer } from "../ui/DocumentViewer";
import { DropOverlay } from "../ui/DropOverlay";
import { EmptyState } from "../ui/EmptyState";
import { FindingCard, type Severity } from "../ui/FindingCard";
import { GoodsTable } from "../ui/GoodsTable";
import { ListRow } from "../ui/ListRow";
import { PreparationSummary, type PreparationSection } from "../ui/PreparationSummary";
import { ShortcutList } from "../ui/ShortcutList";
import { FIELD_DISPLAY_STATUSES } from "../ui/status";
import { StatusDot } from "../ui/StatusDot";
import { SuggestionList } from "../ui/SuggestionList";
import { SummaryTile } from "../ui/SummaryTile";
import { TextField } from "../ui/TextField";
import { TopBar } from "../ui/TopBar";
import { ValueChip } from "../ui/ValueChip";
import { ValueLedger } from "../ui/ValueLedger";
import { Example, Section } from "./Catalogue";
import styles from "./DesignPage.module.css";
import { LayoutSections } from "./LayoutSections";
import { OverlaySections } from "./OverlaySections";
import { SAMPLE_EVIDENCE, SAMPLE_PAGE_URL, SAMPLE_REGIONS } from "./samplePage";
import { XmlSections } from "./XmlSections";

const VARIANTS: [ButtonVariant, MessageKey][] = [
  ["primary", "design.variant.primary"],
  ["secondary", "design.variant.secondary"],
  ["ghost", "design.variant.ghost"],
  ["danger-ghost", "design.variant.dangerGhost"],
];
const DOC_TYPES = ["commercial_invoice", "packing_list", "cmr", "bill_of_lading", "atr"];
const DOC_STATES: DocumentState[] = ["processing", "ready", "failed", "excluded"];
const SEVERITIES: Severity[] = ["blocker", "decision", "check", "info"];

export function DesignPage() {
  const t = useT();
  const { locale, setLocale } = useLocale();
  // The goods table names a column's usual source once, in its header (DESIGN.md §5).
  const usualPackingList = t("provenance.fromDocumentType", { document: t("document.type.packing_list") });
  const fromPackingList = t("provenance.fromDocument", {
    document: t("document.type.packing_list"),
    page: 2,
  });
  const massBody = t("workspace.finding.MASS-02.body", {
    net: formatNumber("1250", locale),
    gross: formatNumber("1226", locale),
  });
  const keep = { label: t("workspace.action.keep_as_is"), onClick: () => {} };
  const enter = { label: t("workspace.action.enter_value"), onClick: () => {} };
  const count = (n: number) => formatNumber(n, locale);
  const preparationLine = t("workspace.preparation.summary", { documents: 3, missing: 2 });
  const preparation: PreparationSection[] = [
    {
      title: t("preparation.documents"),
      rows: [
        { label: t("document.type.commercial_invoice"), note: t("preparation.readBy.text_layer"), value: t("document.pageRange", { first: 1, last: 2 }) },
        { label: t("document.type.packing_list"), note: t("preparation.readBy.ocr"), value: t("document.page", { first: 3 }) },
        { label: t("document.type.cmr"), note: t("preparation.readBy.mixed"), value: t("document.page", { first: 4 }) },
      ],
    },
    {
      title: t("preparation.fields"),
      rows: [
        { label: t("preparation.field.from_documents"), value: count(41) },
        { label: t("preparation.field.derived"), value: count(6) },
        { label: t("preparation.field.missing"), value: count(2) },
      ],
    },
    {
      title: t("preparation.reference"),
      rows: [
        { label: t("preparation.taricDate"), value: formatDate("2026-10-01", locale) },
        { label: t("preparation.rate"), value: `USD · ECB · ${formatDate("2026-09-23", locale)}` },
      ],
    },
  ];

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <div>
          <h1 className={styles.title}>{t("design.title")}</h1>
          <p className={styles.intro}>{t("design.intro")}</p>
        </div>
        <div className={styles.languages} role="group" aria-label={t("app.language.label")}>
          {LOCALES.map((option) => (
            <Button
              key={option}
              size="sm"
              variant={option === locale ? "secondary" : "ghost"}
              aria-pressed={option === locale}
              onClick={() => setLocale(option)}
            >
              {t(`app.language.${option}`)}
            </Button>
          ))}
        </div>
      </header>

      <Section title={t("design.section.buttons")}>
        {VARIANTS.map(([variant, label]) => (
          <div key={variant} className={styles.row}>
            <Example caption={`${t(label)} · ${t("design.state.default")}`}>
              <Button variant={variant} icon={Download}>{t("design.sample.action")}</Button>
            </Example>
            <Example caption={t("design.state.hover")} hover>
              <Button variant={variant}>{t("design.sample.action")}</Button>
            </Example>
            <Example caption={t("design.state.disabled")}>
              <Button variant={variant} disabled>{t("design.sample.action")}</Button>
            </Example>
            <Example caption={t("design.variant.small")}>
              <Button variant={variant} size="sm">{t("design.sample.action")}</Button>
            </Example>
            <Example caption={t("design.variant.iconOnly")}>
              <Button variant={variant} icon={Trash2} aria-label={t("design.sample.remove")} />
            </Example>
          </div>
        ))}
      </Section>

      <Section title={t("design.section.statusDots")}>
        {FIELD_DISPLAY_STATUSES.map((status) => (
          <Example key={status} caption={t(`status.${status}`)}>
            <StatusDot status={status} />
          </Example>
        ))}
      </Section>

      <Section title={t("design.section.valueChips")}>
        <Example caption={t("design.state.default")}>
          <ValueChip value={formatMass("1226", locale)} provenance={fromPackingList} status="auto" />
        </Example>
        <Example caption={t("design.state.hover")} hover>
          <ValueChip value={formatMass("1226", locale)} provenance={fromPackingList} status="auto" />
        </Example>
        <Example caption={t("design.state.selected")}>
          <ValueChip value={formatMass("1226", locale)} provenance={fromPackingList} status="auto" selected />
        </Example>
        <Example caption={t("status.decision")}>
          <ValueChip value={formatMass("1226", locale)} provenance={t("provenance.sourcesDisagree", { count: 2 })} status="decision" />
        </Example>
        <Example caption={t("status.missing")}>
          <ValueChip value={null} provenance={t("provenance.missingForXml")} status="missing" />
        </Example>
        <Example caption={t("status.check")}>
          <ValueChip value={formatCommodityCode("8481808190")} provenance={t("provenance.suggestion", { confidence: formatPercent("82", locale) })} status="check" mono />
        </Example>
        <Example caption={t("status.edited")}>
          <ValueChip value={formatQuantity("240", "PCE", locale)} provenance={t("provenance.editedByYou")} status="edited" />
        </Example>
        <Example caption={t("status.stale")}>
          <ValueChip value={formatMass("1240", locale)} provenance={t("provenance.staleEdit", { value: formatMass("1230", locale) })} status="stale" />
        </Example>
        <Example caption={t("design.state.loading")}>
          <ValueChip value={null} provenance="" status="auto" loading />
        </Example>
      </Section>

      <Section title={t("design.section.summaryTiles")}>
        <Example caption={t("design.state.default")}>
          <SummaryTile label={t("tile.values")} value={formatMoney("48320", "EUR", locale)} sub="FCA · TR" />
        </Example>
        <Example caption={t("design.state.hover")} hover>
          <SummaryTile label={t("tile.shipment")} value="TR → BG" sub={formatDate("2026-10-01", locale)} />
        </Example>
        <Example caption={t("status.decision")}>
          <SummaryTile label={t("tile.packagesAndMass")} value={formatMass("1226", locale)} sub={t("provenance.sourcesDisagree", { count: 2 })} attention />
        </Example>
        <Example caption={t("design.state.selected")}>
          <SummaryTile label={t("tile.customsOffice")} value="BG002002" sub="" selected />
        </Example>
        <Example caption={t("design.state.loading")}>
          <SummaryTile label={t("tile.parties")} value="" sub="" loading />
        </Example>
      </Section>

      <Section title={t("design.section.documentChips")}>
        {DOC_STATES.map((state) => (
          <Example key={state} caption={state === "ready" ? t("design.state.default") : t(`document.state.${state}`)}>
            <DocumentChip docType="commercial_invoice" firstPage={1} lastPage={2} state={state} docTypes={DOC_TYPES} onChangeType={() => {}} />
          </Example>
        ))}
        <Example caption={t("design.state.hover")} hover>
          <DocumentChip docType="cmr" firstPage={3} state="ready" docTypes={DOC_TYPES} onChangeType={() => {}} />
        </Example>
      </Section>

      <Section title={t("design.section.findingCards")}>
        {SEVERITIES.map((severity) => (
          <Example key={severity} caption={t(`severity.${severity}`)}>
            <FindingCard severity={severity} title={t("workspace.finding.MASS-02.title")} body={massBody} actions={[enter, keep]} />
          </Example>
        ))}
        <Example caption={t("design.state.selected")}>
          <FindingCard severity="decision" title={t("workspace.finding.CMD-02.title")} body={t("workspace.finding.CMD-02.body", { before: formatMass("1226", locale), now: formatMass("1230", locale) })} actions={[{ label: t("workspace.action.use_document_value"), onClick: () => {} }, keep]} selected />
        </Example>
        <Example caption={t("provenance.sourcesDisagree", { count: 3 })}>
          <FindingCard
            severity="decision"
            title={t("workspace.finding.MASS-01.title")}
            body={t("workspace.finding.MASS-01.body")}
            sources={[
              { label: t("document.type.packing_list"), value: formatMass("3570", locale) },
              { label: t("document.type.cmr"), value: formatMass("3927", locale) },
              { label: t("document.type.commercial_invoice"), value: formatMass("3570", locale) },
            ]}
            actions={[keep, enter]}
          />
        </Example>
        <Example caption={t("workspace.finding.resolved")}>
          <FindingCard severity="decision" title={t("workspace.finding.VAL-01.title")} body="" resolved onUndo={() => {}} />
        </Example>
      </Section>

      <Section title={t("design.section.textField")}>
        <Example caption={t("design.state.default")}>
          <TextField label={t("login.username")} defaultValue="broker" />
        </Example>
        <Example caption={t("design.state.invalid")}>
          <TextField label={t("login.password")} type="password" defaultValue="secret" error={t("login.error.invalid")} />
        </Example>
        <Example caption={t("design.state.disabled")}>
          <TextField label={t("login.username")} disabled />
        </Example>
      </Section>

      <Section title={t("design.section.topBar")}>
        <div className={styles.wide}>
          <TopBar title={t("app.name")}>
            <Button size="sm" variant="ghost">{t("app.signOut")}</Button>
          </TopBar>
        </div>
      </Section>

      <Section title={t("design.section.emptyState")}>
        <div className={styles.wide}>
          <EmptyState title={t("inbox.empty.title")} body={t("inbox.empty.body")} action={<Button>{t("inbox.drop.choose")}</Button>} />
        </div>
      </Section>

      <Section title={t("design.section.dropOverlay")}>
        <div className={styles.wide}>
          <DropOverlay label={t("inbox.drop.overlay")} contained />
        </div>
      </Section>

      <Section title={t("design.section.goodsTable")}>
        <div className={styles.wide}>
          <GoodsTable
            columns={[
              { key: "description", label: t("field.line.description"), note: usualPackingList, wide: true },
              { key: "net", label: t("field.line.net_mass_kg"), numeric: true, note: usualPackingList },
              { key: "taric", label: t("field.line.commodity_code") },
              { key: "origin", label: t("field.line.origin"), note: t("workspace.table.missingAll", { count: 2 }), attention: true },
              { key: "value", label: t("field.line.amount"), numeric: true },
            ]}
            rows={[
              {
                key: "2",
                cells: {
                  description: <ValueChip value={t("design.goods.longDescription")} provenance="" title={usualPackingList} status="auto" size="lg" wrap />,
                  net: <ValueChip value={formatMass("2250", locale)} provenance="" title={usualPackingList} status="auto" align="end" />,
                  taric: <ValueChip value={formatCommodityCode("8481808190")} provenance={t("provenance.suggestion", { confidence: formatPercent("82", locale) })} status="check" mono />,
                  origin: <ValueChip value={null} provenance="" title={t("status.missing")} status="missing" flaggedInHeader />,
                  value: <ValueChip value={formatMoney("30080", "EUR", locale)} provenance={t("provenance.fromDocumentType", { document: t("document.type.commercial_invoice") })} status="auto" align="end" />,
                },
              },
              {
                key: "1",
                cells: {
                  description: <ValueChip value="Ball valve DN50" provenance="" title={usualPackingList} status="auto" size="lg" wrap />,
                  net: <ValueChip value={formatMass("980.5", locale)} provenance={t("provenance.sourcesDisagree", { count: 2 })} status="decision" align="end" />,
                  taric: <ValueChip value={formatCommodityCode("8481808190")} provenance={t("provenance.suggestion", { confidence: formatPercent("82", locale) })} status="check" mono />,
                  origin: <ValueChip value={null} provenance="" title={t("status.missing")} status="missing" flaggedInHeader />,
                  value: <ValueChip value={formatMoney("18240", "EUR", locale)} provenance={t("provenance.editedByYou")} status="edited" align="end" />,
                },
              },
            ]}
            empty={t("workspace.empty")}
          />
        </div>
        <div className={styles.wide}>
          <GoodsTable columns={[{ key: "description", label: t("field.line.description") }]} rows={[]} empty={t("workspace.empty")} />
        </div>
        <div className={styles.wide}>
          <GoodsTable
            columns={[
              { key: "description", label: t("field.line.description") },
              { key: "net", label: t("field.line.net_mass_kg"), numeric: true },
            ]}
            rows={[]}
            empty={t("workspace.empty")}
            loadingRows={2}
          />
        </div>
      </Section>

      <Section title={t("design.section.listRow")}>
        <div className={styles.wide}>
          <ListRow to="/design" title="TR-0412" meta={formatDate("2026-10-01", locale)} status={t("inbox.status.ready")} />
          <ListRow to="/design" title="CN-0099" meta={formatDate("2026-10-02", locale)} status={t("inbox.status.needs_attention")} attention />
        </div>
      </Section>

      <Section title={t("design.section.documentViewer")}>
        <div className={styles.viewer}>
          <DocumentViewer
            source={{ url: SAMPLE_PAGE_URL, page: 1, polygon: SAMPLE_EVIDENCE }}
            label={t("viewer.label", { document: t("document.type.commercial_invoice"), page: 1 })}
            onExpand={() => {}}
          />
        </div>
        <div className={styles.viewer}>
          <DocumentViewer
            source={{ url: SAMPLE_PAGE_URL, page: 1, polygon: [] }}
            label={t("viewer.label", { document: t("document.type.cmr"), page: 1 })}
          />
        </div>
        <div className={styles.viewer}>
          <DocumentViewer
            source={{ url: SAMPLE_PAGE_URL, page: 1, polygon: [] }}
            label={t("design.viewer.regions")}
            regions={SAMPLE_REGIONS}
          />
        </div>
      </Section>

      <Section title={t("design.section.banner")}>
        <div className={styles.wide}>
          <Banner kind="info">{t("workspace.processing")}</Banner>
        </div>
        <div className={styles.wide}>
          <Banner kind="attention">{t("export.dialog.xmlNeedsInput", { count: 7 })}</Banner>
        </div>
        <div className={styles.wide}>
          <Banner kind="blocker">
            {t("workspace.finding.BLK-01.title")}. {t("workspace.finding.BLK-01.body", { documents: 4 })}
          </Banner>
        </div>
      </Section>

      <Section title={t("design.section.dialog")}>
        <Dialog title={t("export.dialog.title")} open inline onClose={() => {}}>
          <TextField label={t("export.dialog.setting.lrn")} defaultValue="26091700000001H000001" />
          <Banner kind="attention">{t("export.dialog.xmlNeedsInput", { count: 2 })}</Banner>
          <div>
            <Button icon={Download}>{t("export.dialog.xmlIncomplete", { count: 2 })}</Button>
          </div>
        </Dialog>
      </Section>

      <LayoutSections />

      <OverlaySections />

      <XmlSections />

      <Section title={t("design.section.suggestionList")}>
        <div className={styles.inspectorWidth}>
          <SuggestionList
            title={t("workspace.hs.title")}
            useLabel={t("workspace.inspector.useThis")}
            currentLabel={t("workspace.hs.current")}
            onUse={() => {}}
            items={[
              {
                key: "6806209000",
                value: formatCommodityCode("6806209000"),
                description: "Exfoliated vermiculite, expanded clays, foamed slag and similar expanded mineral materials: other",
                reasoning: "Expanded perlite is an expanded mineral material of heading 68.06.",
                details: [
                  t("workspace.hs.sources", { sources: "WCO EN 68.06, CN EN 68062090" }),
                  t("workspace.hs.support", { count: 4 }),
                ],
                current: true,
              },
              {
                key: "2530100000",
                value: formatCommodityCode("2530100000"),
                description: "Vermiculite, perlite and chlorites, unexpanded",
                reasoning: "Only if the perlite is not expanded.",
                details: [t("workspace.hs.support", { count: 0 })],
              },
            ]}
          />
        </div>
      </Section>

      <Section title={t("design.section.valueLedger")}>
        <div className={styles.inspectorWidth}>
          <ValueLedger
            title={t("workspace.value.title")}
            rows={[
              { label: t("workspace.value.itemPrice"), amount: formatMoney("20096", "USD", locale) },
              {
                label: t("workspace.value.rate"),
                amount: `1 EUR = ${formatNumber("1.1411", locale)} USD`,
                note: t("workspace.value.rateSource", { date: formatDate("2026-09-23", locale) }),
              },
              { label: t("workspace.value.priceNational"), amount: formatMoney("17611.07", "EUR", locale) },
              {
                label: t("workspace.value.freight"),
                amount: `+${formatMoney("412.50", "EUR", locale)}`,
                note: t("workspace.value.code", { code: "AK" }),
              },
              { label: t("workspace.value.customsValue"), amount: formatMoney("18023.57", "EUR", locale), total: true },
              { label: t("workspace.value.statisticalValue"), amount: formatMoney("18023.57", "EUR", locale) },
            ]}
          />
        </div>
        <div className={styles.inspectorWidth}>
          <ValueLedger
            title={t("workspace.value.title")}
            rows={[]}
            empty={t("workspace.value.noRate", { currencies: "TRY" })}
          />
        </div>
      </Section>

      <Section title={t("design.section.preparation")}>
        <Example caption={t("design.state.collapsed")}>
          <div className={styles.attentionWidth}>
            <PreparationSummary title={t("preparation.title")} summary={preparationLine} sections={preparation} />
          </div>
        </Example>
        <Example caption={t("design.state.expanded")}>
          <div className={styles.attentionWidth}>
            <PreparationSummary title={t("preparation.title")} summary={preparationLine} sections={preparation} defaultOpen />
          </div>
        </Example>
      </Section>

      <Section title={t("design.section.shortcuts")}>
        <div className={styles.attentionWidth}>
          <ShortcutList
            title={t("workspace.shortcuts.show")}
            closeLabel={t("workspace.shortcuts.close")}
            onClose={() => {}}
            shortcuts={[
              { keys: ["J", "K"], label: t("workspace.shortcuts.next") },
              { keys: ["1", "2", "3"], label: t("workspace.shortcuts.choose") },
              { keys: ["Enter"], label: t("workspace.shortcuts.accept") },
              { keys: ["E"], label: t("workspace.shortcuts.edit") },
              { keys: ["?"], label: t("workspace.shortcuts.toggle") },
            ]}
          />
        </div>
      </Section>

      <Section title={t("design.section.format")}>
        <Example caption="formatNumber">{formatNumber("1234.56", locale)}</Example>
        <Example caption="formatMoney">{formatMoney("48320", "EUR", locale)}</Example>
        <Example caption="formatMass">{formatMass("1226.5", locale)}</Example>
        <Example caption="formatQuantity">{formatQuantity("240", "PCE", locale)}</Example>
        <Example caption="formatCommodityCode"><span className={styles.mono}>{formatCommodityCode("8481808190")}</span></Example>
        <Example caption="formatDate">{formatDate("2026-10-01", locale)}</Example>
        <Example caption="formatPercent">{formatPercent("2.2", locale)}</Example>
      </Section>
    </main>
  );
}
