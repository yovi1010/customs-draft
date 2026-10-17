import { fireEvent, screen, waitFor } from "@testing-library/react";
import { renderWithI18n } from "../test-utils";
import { DocumentViewer } from "./DocumentViewer";
import { loadFile, type LoadedFile } from "./pdfLoader";

vi.mock("./pdfLoader", () => ({ loadFile: vi.fn() }));
const load = vi.mocked(loadFile);

const WORD = [
  { x: 0.1, y: 0.05 },
  { x: 0.3, y: 0.05 },
  { x: 0.3, y: 0.07 },
  { x: 0.1, y: 0.07 },
];

function pdf(pages: number, rotation = 0) {
  const render = vi.fn(async () => rotation);
  const file: LoadedFile = { kind: "pdf", pageCount: pages, render, close: vi.fn() };
  load.mockResolvedValue(file);
  return render;
}

afterEach(() => load.mockReset());

test("an image page shows the evidence polygon", async () => {
  load.mockResolvedValue({ kind: "image", url: "blob:scan", close: vi.fn() });
  renderWithI18n(<DocumentViewer source={{ url: "/f", page: 1, polygon: WORD }} label="CMR, page 1" />);
  expect(await screen.findByAltText("CMR, page 1")).toHaveAttribute("src", "blob:scan");
  const polygon = screen.getByTestId("evidence").querySelector("polygon");
  expect(polygon?.getAttribute("points")).toBe("0.1,0.05 0.3,0.05 0.3,0.07 0.1,0.07");
});

test("a PDF opens on the evidence page; other pages have no highlight", async () => {
  const render = pdf(3);
  renderWithI18n(<DocumentViewer source={{ url: "/f", page: 2, polygon: WORD }} label="Invoice" />);
  await waitFor(() => expect(render).toHaveBeenCalledWith(2, expect.anything()));
  expect(await screen.findByTestId("evidence")).toBeInTheDocument();
  expect(screen.getByText("2 / 3")).toBeInTheDocument();

  fireEvent.click(screen.getByRole("button", { name: "Next page" }));
  await waitFor(() => expect(render).toHaveBeenCalledWith(3, expect.anything()));
  expect(screen.queryByTestId("evidence")).toBeNull();
  expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
});

test("a rotated page rotates the highlight with it", async () => {
  pdf(1, 90);
  renderWithI18n(<DocumentViewer source={{ url: "/f", page: 1, polygon: WORD }} label="B/L" />);
  const svg = await screen.findByTestId("evidence");
  expect(svg.querySelector("polygon")?.getAttribute("points")).toBe(
    "0.95,0.1 0.95,0.3 0.93,0.3 0.93,0.1",
  );
});

test("zoom steps are bounded", async () => {
  pdf(1);
  renderWithI18n(<DocumentViewer source={{ url: "/f", page: 1, polygon: WORD }} label="x" />);
  await screen.findByTestId("evidence");
  expect(screen.getByRole("button", { name: "Zoom out" })).toBeDisabled();
  fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
  fireEvent.click(screen.getByRole("button", { name: "Zoom in" }));
  expect(screen.getByRole("button", { name: "Zoom in" })).toBeDisabled();
});

test("a value without geometry says so, and a failed load says so", async () => {
  pdf(1);
  const { unmount } = renderWithI18n(
    <DocumentViewer source={{ url: "/f", page: 1, polygon: [] }} label="x" />,
  );
  expect(await screen.findByText(/gave no position/)).toBeInTheDocument();
  unmount();
  load.mockRejectedValue(new Error("404"));
  renderWithI18n(<DocumentViewer source={{ url: "/f", page: 1, polygon: WORD }} label="x" />);
  expect(await screen.findByText("The page could not be shown")).toBeInTheDocument();
});

test("regions are drawn by tone for the shown page and can be selected", async () => {
  load.mockResolvedValue({ kind: "image", url: "blob:scan", close: vi.fn() });
  const selected = vi.fn();
  renderWithI18n(
    <DocumentViewer
      source={{ url: "/f", page: 1, polygon: [] }}
      label="Scan"
      regions={[
        { id: "L1", page: 1, polygon: WORD, tone: "high" },
        { id: "L2", page: 1, polygon: WORD, tone: "low", selected: true },
        { id: "L3", page: 2, polygon: WORD, tone: "medium" },
      ]}
      onSelectRegion={selected}
    />,
  );
  await screen.findByAltText("Scan");
  const polygons = screen.getByTestId("regions").querySelectorAll("polygon");
  expect(polygons).toHaveLength(2); // L3 is on another page
  const [first] = polygons;
  if (first) fireEvent.click(first);
  expect(selected).toHaveBeenCalledWith("L1");
});
