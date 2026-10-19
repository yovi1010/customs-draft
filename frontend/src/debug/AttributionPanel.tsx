import { useState } from "react";
import { Link } from "react-router";
import {
  TestCaseExists,
  useSaveTestCase,
  usePacketAttribution,
  type Attribution,
} from "../api/debug";
import { useMeta } from "../api/packets";
import { useLocale, useT, isMessageKey } from "../i18n/i18n";
import { Button } from "../ui/Button";
import { TextField } from "../ui/TextField";
import { formatField, specIndex } from "../workspace/fields";
import styles from "./DebugPage.module.css";

const NAME = /^[a-z0-9]+(-[a-z0-9]+)*$/; // the corpus packet id (corpus/expected.schema.json)

/** "header.x" or "lines[key].x" -> scope and field name. */
export function fieldOf(target: string): {
  scope: "header" | "line";
  field: string;
} {
  const field = target.slice(target.lastIndexOf(".") + 1);
  return { scope: target.startsWith("header.") ? "header" : "line", field };
}

/** A packet's corrected values with their error attribution, and "Save as test case". */
export function AttributionPanel({
  packetId,
  onSelectLine,
}: {
  packetId: string;
  onSelectLine: (lineId: string) => void;
}) {
  const t = useT();
  const { locale } = useLocale();
  const report = usePacketAttribution(packetId);
  const meta = useMeta();
  const save = useSaveTestCase(packetId);
  const [name, setName] = useState("");
  const header = specIndex(meta.data?.header_fields ?? []);
  const lines = specIndex(meta.data?.line_fields ?? []);

  const label = (a: Attribution) => {
    const { scope, field } = fieldOf(a.target);
    const key = `field.${scope}.${field}`;
    return isMessageKey(key) ? t(key) : field;
  };
  const value = (a: Attribution, raw: string | null) => {
    const { scope, field } = fieldOf(a.target);
    const kind = (scope === "header" ? header : lines).get(field)?.kind;
    return formatField(kind, raw, locale) ?? t("debug.attribution.empty");
  };
  const invalid = name !== "" && !NAME.test(name);
  const saveError =
    save.error instanceof TestCaseExists
      ? t("debug.testCase.exists")
      : save.isError
        ? t("debug.testCase.failed")
        : undefined;

  return (
    <section
      className={styles.section}
      aria-label={t("debug.attribution.title")}
    >
      <h4 className={styles.subtitle}>{t("debug.attribution.title")}</h4>
      {report.isError && (
        <p className={styles.muted}>{t("debug.attribution.failed")}</p>
      )}
      {report.data?.attributions.length === 0 && (
        <p className={styles.muted}>{t("debug.attribution.none")}</p>
      )}
      <ul className={styles.list}>
        {report.data?.attributions.map((a) => (
          <li key={a.command_id}>
            <button
              type="button"
              className={styles.line}
              disabled={a.line_ids.length === 0}
              onClick={() => a.line_ids[0] && onSelectLine(a.line_ids[0])}
            >
              {t("debug.attribution.change", {
                field: label(a),
                from: value(a, a.machine_value),
                to: value(a, a.corrected_value),
              })}
              <span className={styles.muted}>
                {" · "}
                {t(`debug.category.${a.category}`)} ·{" "}
                {t(`debug.foundIn.${a.found_in}`)}
              </span>
            </button>
          </li>
        ))}
      </ul>
      <Link className={styles.link} to="/debug/attribution">
        {t("debug.attribution.all")}
      </Link>
      <form
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault();
          if (name && !invalid) save.mutate(name);
        }}
      >
        <TextField
          label={t("debug.testCase.name")}
          value={name}
          placeholder="tr-valves-fca-pallets"
          onChange={(event) => setName(event.target.value)}
          error={invalid ? t("debug.testCase.invalid") : saveError}
        />
        <Button
          type="submit"
          size="sm"
          variant="secondary"
          disabled={!name || invalid || save.isPending}
        >
          {t("debug.testCase.save")}
        </Button>
        <p className={styles.muted}>{t("debug.testCase.anonymise")}</p>
        {save.data && (
          <p className={styles.muted} role="status">
            {t("debug.testCase.saved", {
              path: save.data.path,
              files: save.data.files.length,
            })}
          </p>
        )}
      </form>
    </section>
  );
}
