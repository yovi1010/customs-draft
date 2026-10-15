import { render, type RenderResult } from "@testing-library/react";
import type { ReactElement } from "react";
import type { Locale } from "./format";
import { I18nProvider } from "./i18n/i18n";

export function renderWithI18n(ui: ReactElement, locale: Locale = "en"): RenderResult {
  return render(<I18nProvider locale={locale}>{ui}</I18nProvider>);
}
