/**
 * UI strings (ARCHITECTURE.md §5.7, DESIGN.md §8). ICU MessageFormat catalogues, one per
 * language. Adding a language means adding a catalogue file and an entry in CATALOGUES.
 * Message keys are typed from the English catalogue, so tsc rejects an unknown key.
 */
import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import { IntlProvider, useIntl } from "react-intl";
import type { Locale } from "../format";
import bg from "./bg.json";
import en from "./en.json";

export type MessageKey = keyof typeof en;
export type Catalogue = Record<MessageKey, string>;

export const CATALOGUES: Record<Locale, Catalogue> = { bg, en };
export const DEFAULT_LOCALE: Locale = "bg";

const STORAGE_KEY = "docuai.locale";

function storedLocale(): Locale {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    return value === "bg" || value === "en" ? value : DEFAULT_LOCALE;
  } catch {
    return DEFAULT_LOCALE;
  }
}

type LocaleState = { locale: Locale; setLocale: (locale: Locale) => void };
const LocaleContext = createContext<LocaleState>({ locale: DEFAULT_LOCALE, setLocale: () => {} });

export function I18nProvider({ children, locale: fixed }: { children: ReactNode; locale?: Locale }) {
  const [current, setCurrent] = useState<Locale>(() => fixed ?? storedLocale());
  const locale = fixed ?? current;
  const state = useMemo<LocaleState>(
    () => ({
      locale,
      setLocale: (next) => {
        setCurrent(next);
        try {
          localStorage.setItem(STORAGE_KEY, next);
        } catch {
          // Storage can be unavailable (private mode); the choice then lasts for this tab only.
        }
      },
    }),
    [locale],
  );
  return (
    <LocaleContext.Provider value={state}>
      <IntlProvider locale={locale} messages={CATALOGUES[locale]} defaultLocale={DEFAULT_LOCALE}>
        {children}
      </IntlProvider>
    </LocaleContext.Provider>
  );
}

export function useLocale(): LocaleState {
  return useContext(LocaleContext);
}

export type MessageValues = Record<string, string | number>;

/** t("inbox.title") or t("inbox.drop.received", { count: 3 }). */
export function useT(): (key: MessageKey, values?: MessageValues) => string {
  const intl = useIntl();
  return (key, values) => intl.formatMessage({ id: key }, values);
}

/** For message keys that arrive from the API (finding rule ids, document types). */
export function isMessageKey(key: string): key is MessageKey {
  return key in en;
}
