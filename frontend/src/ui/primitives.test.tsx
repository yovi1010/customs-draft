import { fireEvent, screen } from "@testing-library/react";
import { Download } from "lucide-react";
import { renderWithI18n } from "../test-utils";
import { Button } from "./Button";
import { StatusDot } from "./StatusDot";
import { ValueChip } from "./ValueChip";

describe("Button", () => {
  test("text button clicks", () => {
    const onClick = vi.fn();
    renderWithI18n(<Button variant="primary" onClick={onClick}>Export</Button>);
    fireEvent.click(screen.getByRole("button", { name: "Export" }));
    expect(onClick).toHaveBeenCalledOnce();
  });

  test("icon-only button is named by aria-label", () => {
    renderWithI18n(<Button icon={Download} aria-label="Download" variant="ghost" />);
    expect(screen.getByRole("button", { name: "Download" })).toBeInTheDocument();
  });

  test("defaults to type=button so it never submits a form by accident", () => {
    renderWithI18n(<Button>Go</Button>);
    expect(screen.getByRole("button")).toHaveAttribute("type", "button");
  });
});

describe("StatusDot", () => {
  test("auto has no visible dot but keeps a text label", () => {
    const { container } = renderWithI18n(<StatusDot status="auto" />);
    expect(container.querySelector("[aria-hidden]")).toBeNull();
    expect(screen.getByText("From a document")).toBeInTheDocument();
  });

  test.each([
    ["decision", "Sources disagree"],
    ["missing", "Missing"],
    ["edited", "Edited by you"],
  ] as const)("%s is always paired with text", (status, label) => {
    const { container } = renderWithI18n(<StatusDot status={status} />);
    expect(container.querySelector("[aria-hidden]")).not.toBeNull();
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  test("labels are translated", () => {
    renderWithI18n(<StatusDot status="missing" />, "bg");
    expect(screen.getByText("Липсва")).toBeInTheDocument();
  });
});

describe("ValueChip", () => {
  test("shows value and provenance and selects on click", () => {
    const onSelect = vi.fn();
    renderWithI18n(
      <ValueChip value="1 226 kg" provenance="from packing list" status="auto" onSelect={onSelect} />,
    );
    const chip = screen.getByRole("button", { name: /1 226 kg/ });
    expect(chip).toHaveTextContent("from packing list");
    expect(chip).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(chip);
    expect(onSelect).toHaveBeenCalledOnce();
  });

  test("missing value shows a dash and a selected chip is pressed", () => {
    renderWithI18n(<ValueChip value={null} provenance="Missing" status="missing" selected />);
    const chip = screen.getByRole("button");
    expect(chip).toHaveTextContent("—");
    expect(chip).toHaveAttribute("aria-pressed", "true");
  });

  test("loading renders a skeleton, not a button", () => {
    const { container } = renderWithI18n(
      <ValueChip value="x" provenance="y" status="auto" loading />,
    );
    expect(screen.queryByRole("button")).toBeNull();
    expect(container.querySelector("[aria-busy='true']")).not.toBeNull();
  });
});
