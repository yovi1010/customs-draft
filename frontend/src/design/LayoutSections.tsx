/** /design: the workspace's layout pieces, the AttentionRail (DESIGN.md §5, §6). */
import { formatNumber } from "../format";
import { useLocale, useT } from "../i18n/i18n";
import { AttentionRail } from "../ui/AttentionRail";
import { Example, Section } from "./Catalogue";
import styles from "./DesignPage.module.css";

export function LayoutSections() {
  const t = useT();
  const { locale } = useLocale();
  const rail = (count: number, decisions: boolean) => (
    <div className={styles.railFrame}>
      <AttentionRail
        count={formatNumber(count, locale)}
        decisions={decisions}
        title={t("workspace.attention.title")}
        expandLabel={t("workspace.attention.expand")}
        onExpand={() => {}}
      />
    </div>
  );
  return (
    <Section title={t("design.section.attentionRail")}>
      <Example caption={t("design.rail.checks")}>{rail(3, false)}</Example>
      <Example caption={t("design.rail.decisions")}>{rail(5, true)}</Example>
      <Example caption={t("design.state.hover")} hover>
        {rail(3, false)}
      </Example>
    </Section>
  );
}
