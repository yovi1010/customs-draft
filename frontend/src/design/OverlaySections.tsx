/** /design: the Popover (value editor, document list) and the FileProgress (DESIGN.md §6). */
import { formatEditable } from "../format";
import { useLocale, useT } from "../i18n/i18n";
import { DocumentList } from "../ui/DocumentList";
import { FileProgress } from "../ui/FileProgress";
import { Popover } from "../ui/Popover";
import { ValueEditor } from "../ui/ValueEditor";
import { Example, Section } from "./Catalogue";
import styles from "./DesignPage.module.css";

const DOC_TYPES = ["commercial_invoice", "packing_list", "cmr", "bill_of_lading", "atr"];

export function OverlaySections() {
  const t = useT();
  const { locale } = useLocale();
  return (
    <>
      <Section title={t("design.section.popover")}>
        <Example caption={t("design.popover.valueEditor")}>
          <Popover label={t("field.header.packages_kind")} inline onClose={() => {}}>
            <ValueEditor
              label={t("field.header.packages_kind")}
              hint={t("workspace.editor.hint.packages_kind")}
              value=""
              saveLabel={t("workspace.inspector.save")}
              cancelLabel={t("workspace.editor.cancel")}
              autoFocus={false}
              onSave={() => {}}
              onCancel={() => {}}
            />
          </Popover>
        </Example>
        <Example caption={t("design.popover.valueEditorNumber")}>
          <Popover label={t("field.header.invoice_total")} inline onClose={() => {}}>
            <ValueEditor
              label={t("field.header.invoice_total")}
              value={formatEditable("29800.00", locale)}
              saveLabel={t("workspace.inspector.save")}
              cancelLabel={t("workspace.editor.cancel")}
              autoFocus={false}
              onSave={() => {}}
              onCancel={() => {}}
            />
          </Popover>
        </Example>
        <Example caption={t("design.popover.documentList")}>
          <Popover label={t("workspace.documents.title")} wide inline onClose={() => {}}>
            <DocumentList
              items={[
                { id: "a", docType: "commercial_invoice", firstPage: 1, lastPage: 2, state: "ready", filename: "01-invoice.pdf", role: t("workspace.documents.role.lines") },
                { id: "b", docType: "commercial_invoice", firstPage: 1, lastPage: 1, state: "ready", filename: "09-supplier-invoice.pdf", role: t("workspace.documents.role.upstream") },
                { id: "c", docType: "cmr", firstPage: 1, lastPage: 1, state: "excluded", filename: "03-cmr.pdf" },
              ]}
              docTypes={DOC_TYPES}
              openLabel={t("workspace.documents.open")}
              onChangeType={() => {}}
              onOpen={() => {}}
            />
          </Popover>
        </Example>
      </Section>

      <Section title={t("design.section.fileProgress")}>
        <div className={styles.wide}>
          <FileProgress
            summary={t("workspace.files.summary", { read: 2, total: 3 })}
            files={[
              { name: "01-invoice.pdf", state: "read", note: t("workspace.files.read") },
              { name: "02-packing-list.pdf", state: "unreadable", note: t("workspace.files.unreadable") },
              { name: "03-cmr.pdf", state: "reading", note: t("workspace.files.reading") },
            ]}
          />
        </div>
      </Section>
    </>
  );
}
