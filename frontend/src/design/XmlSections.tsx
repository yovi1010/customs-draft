/** /design: the Review XML view's XmlSection and XmlField (DESIGN.md §5, §6). */
import { formatCommodityCode, formatDateTime, formatEditable, formatMass, formatMoney, formatNumber } from "../format";
import { useLocale, useT } from "../i18n/i18n";
import { Popover } from "../ui/Popover";
import { ValueChip } from "../ui/ValueChip";
import { ValueEditor } from "../ui/ValueEditor";
import { XmlField } from "../ui/XmlField";
import { XmlSection } from "../ui/XmlSection";
import { Example, Section } from "./Catalogue";
import styles from "./DesignPage.module.css";

const CODE = "8481808190";
const LINES = [
  { n: 1, text: "Ball valve DN50", gross: "1180", amount: "1000" },
  { n: 2, text: "Ball valve DN65", gross: "1200", amount: "2000" },
  { n: 4, text: "Ball valve DN80", gross: "1300", amount: "3000" },
];

export function XmlSections() {
  const t = useT();
  const { locale } = useLocale();
  const edit = (label: string) => ({ editLabel: t("xml.edit", { label }), onEdit: () => {} });
  const fromInvoice = t("provenance.fromDocumentType", { document: t("document.type.commercial_invoice") });
  const combined = t("xml.source.combined", { count: 3 });
  const lrnLabel = t("xml.label.lrn");

  return (
    <Section title={t("design.section.xmlReview")}>
      <Example caption={t("design.state.readOnly")}>
        <ValueChip value="H1" provenance={t("xml.source.template")} status="auto" mono readOnly />
      </Example>
      <div className={styles.wide}>
        <XmlSection
          title={t("xml.section.header")}
          fields={
            <>
              <XmlField label={t("xml.label.declaration_code")} element="DECHEA/DeclarationCode"
                chip={{ value: "H1", provenance: t("xml.source.template"), status: "auto", mono: true, readOnly: true }} />
              <XmlField label={lrnLabel} element="DECHEA/Lrn" {...edit(lrnLabel)}
                chip={{ value: "261018DAI3F2A9C41B7", provenance: t("xml.source.lrnProposed"), status: "auto", mono: true, readOnly: true }} />
              <XmlField label={t("field.header.invoice_currency")} element="DECHEA/InvoiceCurrency" {...edit(t("field.header.invoice_currency"))}
                chip={{ value: "EUR", provenance: fromInvoice, status: "auto", selected: true, onSelect: () => {} }} />
              <XmlField label={t("field.header.gross_mass_kg")} element="DECHEA/TotalGrossMassKg" {...edit(t("field.header.gross_mass_kg"))}
                chip={{ value: null, provenance: t("provenance.missingForXml"), status: "missing", onSelect: () => {} }} />
              <XmlField label={t("export.dialog.setting.sender")} element="Sender"
                chip={{ value: null, provenance: t("provenance.missingForXml"), status: "missing", mono: true, readOnly: true }} />
              <XmlField label={t("xml.label.prepared_at")} element="preparationDateAndTime"
                chip={{ value: formatDateTime("2026-10-18T12:00:00", locale), provenance: t("xml.source.generated"), status: "auto", readOnly: true }} />
              <XmlField label={t("xml.label.transport_document")} element="GOODSSHIPMENT/CONSIGNMENT/TransportDocument/referenceNumber" code="N730"
                chip={{ value: "TR-2026-0918", provenance: t("provenance.fromDocumentType", { document: t("document.type.cmr") }), status: "auto", mono: true, onSelect: () => {} }} />
              <XmlField label={t("field.header.exporter_name")} element="EXPORTER/Name" {...edit(t("field.header.exporter_name"))}
                chip={{ value: null, provenance: t("xml.source.optional"), status: "auto", onSelect: () => {} }} />
            </>
          }
        />
      </div>
      <div className={styles.wide}>
        <XmlSection
          title={`${t("xml.item.title", { n: 2, count: 3 })} · ${formatCommodityCode(CODE)}`}
          meta={t("xml.item.combined")}
          fields={
            <>
              <XmlField label={t("xml.label.statistical_value")} element="GOODITEM/StatisticalValue"
                chip={{ value: formatMoney("6118", "EUR", locale), provenance: combined, status: "auto", readOnly: true }} />
              <XmlField label={t("field.line.gross_mass_kg")} element="GOODITEM/Commodity/GOODSMEASURE/GrossMassKg"
                chip={{ value: formatMass("3680", locale), provenance: combined, status: "auto", readOnly: true }} />
              <XmlField label={t("field.line.net_mass_kg")} element="GOODITEM/Commodity/GOODSMEASURE/NetMassKg"
                chip={{ value: null, provenance: t("xml.status.missingOnLine"), status: "missing", readOnly: true }} />
              <XmlField label={t("xml.label.requested_procedure")} element="GOODITEM/Procedure/requestedProcedure"
                chip={{ value: "40", provenance: t("xml.source.template"), status: "auto", mono: true, readOnly: true }} />
            </>
          }
        >
          {LINES.map((line) => (
            <XmlSection
              key={line.n}
              nested
              title={t("xml.line.title", { n: line.n })}
              fields={
                <>
                  <XmlField label={t("field.line.description")} element="GOODITEM/Commodity/descriptionOfGoods" {...edit(t("field.line.description"))}
                    chip={{ value: line.text, provenance: fromInvoice, status: "auto", onSelect: () => {} }} />
                  <XmlField label={t("field.line.commodity_code")} element="GOODITEM/Commodity/CommodityCode" {...edit(t("field.line.commodity_code"))}
                    chip={{ value: formatCommodityCode(CODE), provenance: fromInvoice, status: "auto", mono: true, onSelect: () => {} }} />
                  <XmlField label={t("field.line.gross_mass_kg")} element="GOODITEM/Commodity/GOODSMEASURE/GrossMassKg" {...edit(t("field.line.gross_mass_kg"))}
                    chip={{ value: formatMass(line.gross, locale), provenance: fromInvoice, status: "auto", onSelect: () => {} }} />
                  <XmlField label={t("field.line.net_mass_kg")} element="GOODITEM/Commodity/GOODSMEASURE/NetMassKg" {...edit(t("field.line.net_mass_kg"))}
                    chip={line.n === 2
                      ? { value: null, provenance: t("provenance.missingForXml"), status: "missing", onSelect: () => {} }
                      : { value: formatMass(String(Number(line.gross) - 80), locale), provenance: t("provenance.editedByYou"), status: "edited", onSelect: () => {} }} />
                  <XmlField label={t("field.line.amount")} element="GOODITEM/StatisticalValue" {...edit(t("field.line.amount"))}
                    chip={{ value: formatMoney(line.amount, "EUR", locale), provenance: fromInvoice, status: "auto", onSelect: () => {} }} />
                  <XmlField label={t("field.line.packages_count")} element="GOODITEM/PACKAGING/NumberOfPackages" {...edit(t("field.line.packages_count"))}
                    chip={{ value: formatNumber(line.n, locale), provenance: fromInvoice, status: "auto", onSelect: () => {} }} />
                </>
              }
            />
          ))}
        </XmlSection>
      </div>
      <Example caption={t("design.xml.editing")}>
        <div className={styles.attentionWidth}>
          <XmlField label={t("field.line.gross_mass_kg")} element="GOODITEM/Commodity/GOODSMEASURE/GrossMassKg" {...edit(t("field.line.gross_mass_kg"))}
            chip={{ value: formatMass("1200", locale), provenance: fromInvoice, status: "auto", onSelect: () => {} }}
            editor={
              <Popover label={t("field.line.gross_mass_kg")} inline onClose={() => {}}>
                <ValueEditor label={t("field.line.gross_mass_kg")} value={formatEditable("1200", locale)}
                  saveLabel={t("workspace.inspector.save")} cancelLabel={t("workspace.editor.cancel")}
                  autoFocus={false} onSave={() => {}} onCancel={() => {}} />
              </Popover>
            } />
        </div>
      </Example>
    </Section>
  );
}
