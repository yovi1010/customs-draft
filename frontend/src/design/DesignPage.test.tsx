import { fireEvent, screen } from "@testing-library/react";
import { I18nProvider } from "../i18n/i18n";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { DesignPage } from "./DesignPage";

describe("/design", () => {
  test("shows every component section and switches language", () => {
    render(
      <I18nProvider>
        <MemoryRouter>
          <DesignPage />
        </MemoryRouter>
      </I18nProvider>,
    );
    for (const name of ["Button", "StatusDot", "ValueChip", "SummaryTile", "DocumentChip", "FindingCard",
      "PreparationSummary", "ShortcutList", "AttentionRail"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
    expect(screen.getByRole("heading", { level: 1, name: "Дизайн система" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "English" }));
    expect(screen.getByRole("heading", { level: 1, name: "Design system" })).toBeInTheDocument();
  });

  test("shows no raw message keys", () => {
    const { container } = render(
      <I18nProvider locale="en">
        <MemoryRouter>
          <DesignPage />
        </MemoryRouter>
      </I18nProvider>,
    );
    expect(container.textContent).not.toMatch(/\b(workspace|design|status|provenance|document|preparation)\.[a-zA-Z]/);
  });
});
