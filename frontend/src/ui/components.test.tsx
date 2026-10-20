import { fireEvent, screen } from "@testing-library/react";
import { renderWithI18n } from "../test-utils";
import { DocumentChip } from "./DocumentChip";
import { FindingCard } from "./FindingCard";
import { SummaryTile } from "./SummaryTile";

const TYPES = ["commercial_invoice", "packing_list", "cmr"] as const;

describe("SummaryTile", () => {
  test("opens on click and shows label, value and sub-line", () => {
    const onOpen = vi.fn();
    renderWithI18n(
      <SummaryTile label="Values" value="48,320.00 EUR" sub="FCA Izmir" onOpen={onOpen} />,
    );
    const tile = screen.getByRole("button", { name: /Values/ });
    expect(tile).toHaveTextContent("48,320.00 EUR");
    fireEvent.click(tile);
    expect(onOpen).toHaveBeenCalledOnce();
  });
});

describe("DocumentChip", () => {
  test("shows the translated type and page range, and changes type", () => {
    const onChangeType = vi.fn();
    renderWithI18n(
      <DocumentChip
        docType="packing_list"
        firstPage={3}
        lastPage={4}
        state="ready"
        docTypes={TYPES}
        onChangeType={onChangeType}
      />,
      "bg",
    );
    expect(screen.getAllByText("Опаковъчен лист").length).toBeGreaterThan(0);
    expect(screen.getByText("с. 3–4")).toBeInTheDocument();
    fireEvent.change(screen.getByRole("combobox", { name: "Промяна на вида документ" }), {
      target: { value: "cmr" },
    });
    expect(onChangeType).toHaveBeenCalledWith("cmr");
  });

  test.each([
    ["processing", "Reading…", true],
    ["failed", "Couldn’t read", false],
    ["excluded", "Excluded", false],
  ] as const)("%s state says so in words", (state, note, disabled) => {
    renderWithI18n(
      <DocumentChip
        docType="cmr"
        firstPage={1}
        state={state}
        docTypes={TYPES}
        onChangeType={() => {}}
      />,
    );
    expect(screen.getByText(note)).toBeInTheDocument();
    expect(screen.getByRole("combobox").hasAttribute("disabled")).toBe(disabled);
  });

  test("an unknown type falls back to 'Other document', never a raw key", () => {
    renderWithI18n(<DocumentChip docType="mill_test" firstPage={1} state="ready" docTypes={[]} />);
    expect(screen.getByText("Other document")).toBeInTheDocument();
  });
});

describe("FindingCard", () => {
  test("shows severity, title, body and runs the recommended action", () => {
    const useCmr = vi.fn();
    const onSelect = vi.fn();
    renderWithI18n(
      <FindingCard
        severity="decision"
        title="Package count differs"
        body="Packing list 10 PX · CMR 12 PX. Draft uses packing list (precedence)."
        actions={[
          { label: "Use CMR", onClick: useCmr },
          { label: "Keep packing list", onClick: () => {} },
        ]}
        onSelect={onSelect}
      />,
    );
    expect(screen.getByText("Decision")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Package count differs/ }));
    expect(onSelect).toHaveBeenCalledOnce();
    fireEvent.click(screen.getByRole("button", { name: "Use CMR" }));
    expect(useCmr).toHaveBeenCalledOnce();
  });

  test("sources stand in for the body, which stays under More", () => {
    renderWithI18n(
      <FindingCard
        severity="decision"
        title="Gross mass differs"
        body="The documents give different gross masses."
        sources={[
          { label: "Packing list", value: "3 570 kg" },
          { label: "CMR", value: "3 927 kg" },
        ]}
      />,
    );
    expect(screen.getByText("CMR")).toBeInTheDocument();
    expect(screen.getByText("3 927 kg")).toBeInTheDocument();
    expect(screen.queryByText("The documents give different gross masses.")).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "More" }));
    expect(screen.getByText("The documents give different gross masses.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Less" })).toHaveAttribute("aria-expanded", "true");
  });

  test("resolved collapses to one line with Undo", () => {
    const onUndo = vi.fn();
    renderWithI18n(
      <FindingCard severity="check" title="Net mass" body="hidden" resolved onUndo={onUndo} />,
    );
    expect(screen.queryByText("hidden")).toBeNull();
    expect(screen.getByText("Resolved")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    expect(onUndo).toHaveBeenCalledOnce();
  });
});
