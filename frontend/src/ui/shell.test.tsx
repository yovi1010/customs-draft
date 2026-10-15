import { fireEvent, screen } from "@testing-library/react";
import { renderWithI18n } from "../test-utils";
import { DropOverlay } from "./DropOverlay";
import { EmptyState } from "./EmptyState";
import { TextField } from "./TextField";
import { TopBar } from "./TopBar";

describe("TextField", () => {
  test("is labelled and reports changes", () => {
    const onChange = vi.fn();
    renderWithI18n(<TextField label="Username" value="" onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "broker" } });
    expect(onChange).toHaveBeenCalledOnce();
  });

  test("an error is announced and linked to the input", () => {
    renderWithI18n(<TextField label="Password" type="password" error="Not correct" />);
    const input = screen.getByLabelText("Password");
    expect(input).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("alert")).toHaveTextContent("Not correct");
    expect(input.getAttribute("aria-describedby")).toBe(screen.getByRole("alert").id);
  });
});

describe("TopBar, EmptyState, DropOverlay", () => {
  test("TopBar shows the title and its actions", () => {
    renderWithI18n(
      <TopBar title="DocuAI">
        <button type="button">Sign out</button>
      </TopBar>,
    );
    expect(screen.getByRole("banner")).toHaveTextContent("DocuAI");
    expect(screen.getByRole("button", { name: "Sign out" })).toBeInTheDocument();
  });

  test("EmptyState shows title, body and action", () => {
    renderWithI18n(
      <EmptyState title="Drop a packet" body="Explanation" action={<button type="button">Choose</button>} />,
    );
    expect(screen.getByText("Drop a packet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Choose" })).toBeInTheDocument();
  });

  test("DropOverlay announces itself", () => {
    renderWithI18n(<DropOverlay label="Drop to create a packet" />);
    expect(screen.getByRole("status")).toHaveTextContent("Drop to create a packet");
  });
});
