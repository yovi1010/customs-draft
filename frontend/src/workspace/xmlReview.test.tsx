import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { PreviewRow, XmlPreview } from "../api/exports";
import type { Meta, PacketView } from "../api/packets";
import { routes } from "../app/App";
import { I18nProvider } from "../i18n/i18n";

const field = (value: string | null, docType = "commercial_invoice") => ({
  value, status: value ? "auto" : "missing",
  decision: { candidates: value ? [{ value, doc_type: docType, document_id: "sha:1-2", observation_ids: ["o"], confidence: "0.95" }] : [],
    chosen_by: value ? "rule" : "no_source", finding_ids: [] },
});  // prettier-ignore

const LINES = [
  ["row-1", "Ball valve DN50", "1180"],
  ["row-2", "Ball valve DN65", "1200"],
  ["row-3", "Ball valve DN80", null],
] as const;

const VIEW = {
  packet: { packet_id: "pkt-1", name: "TR-0412", status: "needs_attention", created_at: "2026-10-01T10:00:00Z" },
  state: {
    documents: [{ document_id: "sha:1-2", doc_type: "commercial_invoice", excluded: false, superseded_by: null }],
    commands: [], findings: [],
    draft: {
      header: { invoice_currency: field("EUR") },
      lines: LINES.map(([key, text, gross]) => ({
        line_key: key, source_document_id: "sha:1-2",
        fields: { description: field(text), commodity_code: field("8481808190"), gross_mass_kg: field(gross) },
      })),
    },
  },
  preparation: { documents: [], fields: { from_documents: 0, derived: 0, suggested: 0, edited: 0, missing: 0 },
    open_decisions: 0, open_checks: 0, taric_date: "2026-10-01",
    rate: { currency: "USD", published_on: "2026-09-24", source: "ECB" }, extractor_versions: [], models: [] },
} as unknown as PacketView;  // prettier-ignore

const META = {
  header_fields: [{ name: "invoice_currency", scope: "header", kind: "currency", eucdm: null, required_for_xml: true }],
  line_fields: [{ name: "gross_mass_kg", scope: "line", kind: "mass", eucdm: null, required_for_xml: true }],
  document_types: [{ doc_type: "commercial_invoice", tier: 1 }],
} as Meta;  // prettier-ignore

const row = (r: Partial<PreviewRow> & Pick<PreviewRow, "element" | "label" | "source">): PreviewRow =>
  ({ value: null, kind: "code", status: "ok", ...r }) as PreviewRow;
const lineRows = (key: string, text: string, gross: string | null) => [
  row({ element: "GOODITEM/Commodity/descriptionOfGoods", label: "description", value: text, kind: "text", source: "draft", path: `lines[${key}].description` }),
  row({ element: "GOODITEM/Commodity/CommodityCode", label: "commodity_code", value: "8481808190", kind: "commodity", source: "draft", path: `lines[${key}].commodity_code` }),
  row({ element: "GOODITEM/Commodity/GOODSMEASURE/GrossMassKg", label: "gross_mass_kg", value: gross, kind: "mass", source: "draft", path: `lines[${key}].gross_mass_kg`, status: gross ? "ok" : "missing" }),
];  // prettier-ignore

const PREVIEW: XmlPreview = {
  sections: [
    { kind: "header", lines: [], rows: [
      row({ element: "DECHEA/DeclarationCode", label: "declaration_code", value: "H1", source: "template" }),
      row({ element: "DECHEA/Lrn", label: "lrn", value: "261001DAIPKT1", source: "lrn", path: "export.lrn" }),
      row({ element: "DECHEA/InvoiceCurrency", label: "invoice_currency", value: "EUR", kind: "currency", source: "draft", path: "header.invoice_currency" }),
    ] },
    { kind: "message", lines: [], rows: [
      row({ element: "Sender", label: "sender", source: "company", path: "export.sender", status: "missing" }),
    ] },
    { kind: "item", item_number: 1, rows: [
      row({ element: "GOODITEM/StatisticalValue", label: "statistical_value", value: "6000.00", kind: "money", unit: "EUR", source: "calculated" }),
      row({ element: "GOODITEM/Commodity/CommodityCode", label: "commodity_code", value: "8481808190", kind: "commodity", source: "calculated" }),
      row({ element: "GOODITEM/Commodity/GOODSMEASURE/GrossMassKg", label: "gross_mass_kg", kind: "mass", source: "calculated", status: "missing" }),
    ], lines: LINES.map(([key, text, gross], i) => ({ line_key: key, number: i + 1, rows: lineRows(key, text, gross) })) },
  ],
};  // prettier-ignore

function stub() {
  const posted: unknown[] = [];
  const previewLrns: string[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const url = new URL(request.url);
    const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
    if (url.pathname === "/api/auth/me") return json({ username: "broker", role: "admin", locale: "en" });
    if (url.pathname === "/api/meta") return json(META);
    if (url.pathname === "/api/packets/pkt-1/commands") {
      posted.push(await request.json());
      return json(VIEW);
    }
    if (url.pathname === "/api/packets/pkt-1") return json(VIEW);
    if (url.pathname === "/api/packets/pkt-1/export/preview") {
      previewLrns.push(url.searchParams.get("lrn") ?? "");
      return json(PREVIEW);
    }
    if (url.pathname === "/api/packets/pkt-1/export")
      return json({ xml_complete: false, xsd_errors: [], open_findings: 0, lrn: "261001DAIPKT1",
        gaps: [{ target: `lines[row-3].gross_mass_kg`, element: "GrossMassKg", reason: "missing" }] });
    if (url.pathname === "/api/company/settings") {
      if (request.method === "PUT") posted.push(await request.json());
      return json({ lodging_office: "BG005800" });
    }
    return new Response(null, { status: 404 });
  });  // prettier-ignore
  return { posted, previewLrns };
}

async function openReview() {
  render(
    <I18nProvider locale="en">
      <QueryClientProvider client={new QueryClient()}>
        <RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/packets/pkt-1"] })} />
      </QueryClientProvider>
    </I18nProvider>,
  );
  fireEvent.click(await screen.findByRole("button", { name: "Export" }));
  fireEvent.click(await screen.findByRole("button", { name: "Review XML" }));
  return screen.findByRole("region", { name: /XML goods item 1/ });
}

afterEach(() => vi.unstubAllGlobals());

test("a goods item of 3 lines shows each line on its own, under the item's combined values", async () => {
  stub();
  const item = await openReview();
  expect(within(item).getByRole("heading", { level: 3 })).toHaveTextContent(
    "XML goods item 1 · 3 invoice lines · 8481 80 81 90",
  );
  const lines = within(item).getAllByRole("region", { name: /^Invoice line/ });
  expect(lines).toHaveLength(3);
  LINES.forEach(([, text], i) => expect(within(lines[i] as HTMLElement).getByText(text)).toBeInTheDocument());
  // The combined value is calculated and read-only: plain text, no edit button.
  expect(within(item).getByText("6,000.00 EUR")).toBeInTheDocument();
  expect(within(item).getAllByText("calculated from 3 lines · edit the lines")).not.toHaveLength(0);
  expect(within(item).queryByRole("button", { name: "Edit Statistical value" })).toBeNull();
  // A line missing a value is amber; its neighbours are not.
  expect(within(lines[2] as HTMLElement).getByText("Missing · required for XML")).toBeInTheDocument();
  expect(within(lines[0] as HTMLElement).queryByText("Missing · required for XML")).toBeNull();
  expect(within(item).getByText("Missing on a line · fill in the line")).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "BG415A XML · 1 value missing" })).toBeInTheDocument();
});

test("editing one line's value sends SetValue for that line only", async () => {
  const { posted } = stub();
  const item = await openReview();
  const second = within(item).getAllByRole("region", { name: /^Invoice line/ })[1] as HTMLElement;
  fireEvent.click(within(second).getByRole("button", { name: "Edit Gross (kg)" }));
  const editor = await screen.findByRole("dialog", { name: "Gross (kg)" });
  fireEvent.change(within(editor).getByLabelText("Gross (kg)"), { target: { value: "1,250.5" } });
  fireEvent.click(within(editor).getByRole("button", { name: "Save" }));
  await waitFor(() =>
    expect(posted).toContainEqual({ kind: "SetValue", target: "lines[row-2].gross_mass_kg", value: "1250.5", before: "1200" }),
  );
});

test("template rows are read-only; the LRN and company settings are edited in place", async () => {
  const { posted, previewLrns } = stub();
  await openReview();
  const header = screen.getByRole("region", { name: "Declaration" });
  expect(within(header).getByText("declaration template · fixed")).toBeInTheDocument();
  expect(within(header).queryByRole("button", { name: "Edit Declaration code" })).toBeNull();
  fireEvent.click(within(header).getByRole("button", { name: "Edit LRN" }));
  const lrn = await screen.findByRole("dialog", { name: "LRN" });
  fireEvent.change(within(lrn).getByLabelText("LRN"), { target: { value: "26100100000001H000001" } });
  fireEvent.click(within(lrn).getByRole("button", { name: "Save" }));
  await waitFor(() => expect(previewLrns).toContain("26100100000001H000001"));
  const message = screen.getByRole("region", { name: "Message" });
  fireEvent.click(within(message).getByRole("button", { name: "Edit MISV sender" }));
  const sender = await screen.findByRole("dialog", { name: "MISV sender" });
  fireEvent.change(within(sender).getByLabelText("MISV sender"), { target: { value: "Broker" } });
  fireEvent.click(within(sender).getByRole("button", { name: "Save" }));
  await waitFor(() => expect(posted).toContainEqual({ lodging_office: "BG005800", sender: "Broker" }));
});

test("selecting a draft value opens it in the inspector; Back returns to the draft", async () => {
  stub();
  await openReview();
  const header = screen.getByRole("region", { name: "Declaration" });
  fireEvent.click(within(header).getByRole("button", { name: /EUR/ }));
  expect(await screen.findByRole("button", { name: "Close (Esc)" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Back to the draft" }));
  expect(await screen.findByRole("table")).toBeInTheDocument();
});
