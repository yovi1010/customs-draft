import { IntlMessageFormat } from "intl-messageformat";
import { LOCALES } from "../format";
import { CATALOGUES } from "./i18n";

const keysOf = (locale: (typeof LOCALES)[number]) => Object.keys(CATALOGUES[locale]).sort();

describe("i18n catalogues", () => {
  test.each(LOCALES)("%s has exactly the same keys as en", (locale) => {
    const missing = keysOf("en").filter((key) => !(key in CATALOGUES[locale]));
    const extra = keysOf(locale).filter((key) => !(key in CATALOGUES.en));
    expect({ missing, extra }).toEqual({ missing: [], extra: [] });
  });

  test.each(LOCALES)("%s messages are non-empty, valid ICU", (locale) => {
    for (const [key, message] of Object.entries(CATALOGUES[locale])) {
      expect(message.trim(), key).not.toBe("");
      expect(() => new IntlMessageFormat(message, locale), key).not.toThrow();
    }
  });

  test.each(LOCALES)("%s messages use the same placeholders as en", (locale) => {
    const placeholders = (message: string) =>
      // `{name}` or `{name, select …}`; the first word of a select branch is not a placeholder.
      [...message.matchAll(/\{(\w+)\s*[,}]/g)].map((match) => match[1]).sort();
    for (const [key, message] of Object.entries(CATALOGUES.en)) {
      const translated = CATALOGUES[locale][key as keyof typeof CATALOGUES.en];
      expect(new Set(placeholders(translated)), key).toEqual(new Set(placeholders(message)));
    }
  });

  test("bg plurals follow Bulgarian rules", () => {
    const message = new IntlMessageFormat(CATALOGUES.bg["provenance.sourcesDisagree"], "bg");
    expect(message.format({ count: 1 })).toBe("1 източник се различава");
    expect(message.format({ count: 3 })).toBe("3 източника се различават");
  });
});
