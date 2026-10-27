import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import type { Meta, PacketView } from "../api/packets";
import { routes } from "../app/App";
import { I18nProvider } from "../i18n/i18n";
import { loadFile } from "../ui/pdfLoader";

vi.mock("../ui/pdfLoader", () => ({ loadFile: vi.fn() }));
vi.mocked(loadFile).mockResolvedValue({
  kind: "pdf",
  pageCount: 2,
  render: async () => 0,
  close: () => {},
});

const SHA = "a".repeat(64);
const candidate = (value: string, docType: string, id: string, page = 1) => ({
  value, doc_type: docType, document_id: docType, observation_ids: [id], confidence: "0.95",
  evidence: { file_sha256: SHA, page_number: page, printed: value,
    polygon: [{ x: 0.1, y: 0.1 }, { x: 0.2, y: 0.1 }, { x: 0.2, y: 0.12 }, { x: 0.1, y: 0.12 }] },
});  // prettier-ignore

const field = (value: string | null, status: string, candidates = [] as ReturnType<typeof candidate>[], findingIds: string[] = []) => ({
  value, status, decision: { candidates, chosen_by: value ? "rule" : "no_source", finding_ids: findingIds },
});  // prettier-ignore

const VIEW = {
  packet: { packet_id: "pkt-1", name: "TR-0412", status: "needs_attention", created_at: "2026-10-01T10:00:00Z" },
  state: {
    documents: [{ document_id: "sha:1-2", doc_type: "commercial_invoice", excluded: false, superseded_by: null }],
    commands: [],
    findings: [{
      finding_id: "VAL-01:header.invoice_total", rule_id: "VAL-01", severity: "decision",
      targets: ["header.invoice_total"], observation_ids: [], message_key: "workspace.finding.VAL-01",
      params: { sum: "1999.00", total: "2000.00", difference: "-1.00", currency: "EUR" },
      actions: [
        { kind: "SetValue", target: "header.invoice_total", payload: {}, label_key: "workspace.action.enter_value" },
        { kind: "AcceptFinding", target: "header.invoice_total", payload: {}, label_key: "workspace.action.keep_as_is" },
      ],
      impact: "1.00", accepted: false,
    }],
    draft: {
      header: {
        invoice_currency: field("EUR", "auto", [candidate("EUR", "commercial_invoice", "o1")]),
        invoice_total: field("2000.00", "auto", [candidate("2000.00", "commercial_invoice", "o2")], ["VAL-01:header.invoice_total"]),
        gross_mass_kg: field("1226.00", "decision", [
          candidate("1226.00", "packing_list", "o3"), candidate("1.230,00", "commercial_invoice", "o4", 2),
        ]),
      },
      lines: [{
        line_key: "row-1", source_document_id: "sha:1-2",
        fields: {
          description: field("Ball valve DN50", "auto", [candidate("Ball valve DN50", "commercial_invoice", "o5")]),
          amount: field("1999.00", "auto", [candidate("1999.00", "commercial_invoice", "o6")]),
          commodity_code: field("8481808190", "auto", [candidate("8481808190", "commercial_invoice", "o7")]),
        },
      }],
      hs_suggestions: [{
        line_key: "row-1", suggester_version: "hs_suggest.v1:test",
        codes: [
          { code: "8481808190", description: "Other", reasoning: "A ball valve.", sources: ["WCO EN 84.81"], support: 3 },
          { code: "8481808199", description: "Other valves", reasoning: "If not a ball valve.", sources: [], support: 0 },
        ],
      }],
    },
  },
  preparation: {
    documents: [{ document_id: "sha:1-2", doc_type: "commercial_invoice", first_page: 1, last_page: 2,
      read_by: "text_layer", excluded: false }],
    fields: { from_documents: 6, derived: 0, suggested: 0, edited: 0, missing: 1 },
    open_decisions: 1, open_checks: 0, taric_date: "2026-10-01",
    rate: { currency: "USD", published_on: "2026-09-24", source: "ECB" },
    extractor_versions: ["invoice.v3:abc123"],
    models: [{ stage: "extract", provider: "anthropic", model: "claude-test" }],
  },
} as unknown as PacketView;  // prettier-ignore

const spec = (name: string, scope: string, kind: string) => ({ name, scope, kind, eucdm: null, required_for_xml: false });
const META: Meta = {
  header_fields: [spec("invoice_currency", "header", "currency"), spec("invoice_total", "header", "amount"),
    spec("gross_mass_kg", "header", "mass")],
  line_fields: [spec("description", "line", "text"), spec("amount", "line", "amount"),
    spec("commodity_code", "line", "code")],
  document_types: [{ doc_type: "commercial_invoice", tier: 1 }, { doc_type: "packing_list", tier: 1 }],
} as Meta;  // prettier-ignore

function stub(view: PacketView = VIEW) {
  const posted: unknown[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
    if (path === "/api/auth/me") return json({ username: "broker", role: "admin", locale: "en" });
    if (path === "/api/meta") return json(META);
    if (path === "/api/packets/pkt-1/commands") {
      posted.push(await request.json());
      return json(view);
    }
    if (path === "/api/packets/pkt-1") return json(view);
    if (path === "/api/packets/pkt-1/export") return json(READINESS);
    if (path === "/api/company/settings") {
      if (request.method === "PUT") posted.push(await request.json());
      return json({ lodging_office: "BG005800" });
    }
    return new Response(null, { status: 404 });
  });  // prettier-ignore
  return posted;
}

const READINESS = {
  xml_complete: false, xsd_errors: ["BG415A: element Sender missing"], open_findings: 1, lrn: "260917DAI3F2A9C41B7",
  gaps: [{ target: "header.gross_mass_kg", element: "TotalGrossMassKg", reason: "missing" },
         { target: "export.sender", element: "sender", reason: "missing" }],
};  // prettier-ignore

function renderWorkspace() {
  render(
    <I18nProvider locale="en">
      <QueryClientProvider client={new QueryClient()}>
        <RouterProvider router={createMemoryRouter(routes, { initialEntries: ["/packets/pkt-1"] })} />
      </QueryClientProvider>
    </I18nProvider>,
  );
}

afterEach(() => vi.unstubAllGlobals());

test("shows tiles, formatted lines and the attention queue", async () => {
  stub();
  renderWorkspace();
  expect(await screen.findByText("TR-0412")).toBeInTheDocument();
  const table = screen.getByRole("table");
  expect(within(table).getByText("Ball valve DN50")).toBeInTheDocument();
  // Thin spaces group the code; Testing Library normalises them to plain spaces.
  expect(within(table).getByText("8481 80 81 90")).toBeInTheDocument();
  expect(screen.getByText("Line total differs from invoice total")).toBeInTheDocument();
  expect(screen.getByText("Unsigned local draft · not a filing")).toBeInTheDocument();
  expect(screen.getByText("1 decision · 0 checks")).toBeInTheDocument();
});

test("choosing another document's value sends ChooseCandidate", async () => {
  const posted = stub();
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: /Packages and mass/ }));
  const inspector = screen.getByText("What each document says").parentElement as HTMLElement;
  const rows = within(inspector).getAllByRole("listitem");
  fireEvent.click(within(rows[1] as HTMLElement).getByRole("button", { name: "Use this" }));
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({ kind: "ChooseCandidate", target: "header.gross_mass_kg", observation_id: "o4", before: "1226.00" });
});

test("entering a value sends SetValue with what the user saw", async () => {
  const posted = stub();
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: /Line total differs/ }));
  const input = screen.getByLabelText("Value");
  fireEvent.change(input, { target: { value: "1999.00" } });
  fireEvent.click(screen.getByRole("button", { name: "Save" }));
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({ kind: "SetValue", target: "header.invoice_total", value: "1999.00", before: "2000.00" });
});

test("keeping a finding as is sends AcceptFinding", async () => {
  const posted = stub();
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: "Keep as is" }));
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({ kind: "AcceptFinding", target: "header.invoice_total", finding_id: "VAL-01:header.invoice_total" });
});

test("the inspector shows each source's page with the value highlighted", async () => {
  stub();
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: /Packages and mass/ }));
  const tabs = screen.getByRole("tablist", { name: "Sources" });
  expect(within(tabs).getAllByRole("tab").map((tab) => tab.textContent)).toEqual([
    "Packing list",
    "Invoice",
  ]);
  expect(await screen.findByRole("figure", { name: "Packing list, page 1" })).toBeInTheDocument();
  expect(screen.getByText("Printed: 1226.00")).toBeInTheDocument();
  expect(vi.mocked(loadFile)).toHaveBeenLastCalledWith(`/api/packets/pkt-1/files/${SHA}`);

  fireEvent.click(within(tabs).getByRole("tab", { name: "Invoice" }));
  expect(await screen.findByRole("figure", { name: "Invoice, page 2" })).toBeInTheDocument();
  expect(screen.getByText("Printed: 1.230,00")).toBeInTheDocument();
});

test("a blocker shows as a banner, not as a card in the queue", async () => {
  const blocked = structuredClone(VIEW) as PacketView;
  blocked.state.findings = [{
    finding_id: "BLK-01:packet", rule_id: "BLK-01", severity: "blocker", targets: ["packet"],
    observation_ids: [], message_key: "workspace.finding.BLK-01", params: { documents: "3" },
    actions: [], impact: "0", accepted: false,
  }];  // prettier-ignore
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const body = path === "/api/auth/me" ? { username: "b", role: "admin", locale: "en" }
      : path === "/api/meta" ? META : blocked;  // prettier-ignore
    return new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
  });
  renderWorkspace();
  const banner = await screen.findByRole("alert");
  expect(banner).toHaveTextContent("No invoice found");
  expect(banner).toHaveTextContent("None of the 3 documents was read as an invoice");
  expect(screen.getByText("Nothing needs your attention")).toBeInTheDocument();
});


test("a missing code's card takes the suggested code with one click", async () => {
  const missing = structuredClone(VIEW) as PacketView;
  const target = "lines[row-1].commodity_code";
  missing.state.findings = [{
    finding_id: `HS-00:${target}`, rule_id: "HS-00", severity: "decision", targets: [target],
    observation_ids: [], message_key: "workspace.finding.HS-00",
    params: { code: "8481808190", description: "Ball valve DN50" },
    actions: [
      { kind: "SetValue", target, payload: { value: "8481808190" }, label_key: "workspace.action.use_suggested_code" },
      { kind: "SetValue", target, payload: {}, label_key: "workspace.action.enter_value" },
      { kind: "AcceptFinding", target, payload: {}, label_key: "workspace.action.keep_as_is" },
    ],
    impact: "0", accepted: false,
  }];  // prettier-ignore
  const posted = stub(missing);
  renderWorkspace();
  expect(await screen.findByText("Commodity code missing")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Use suggested code" }));
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({ kind: "SetValue", target, value: "8481808190", before: "8481808190" });
});

test("export dialog offers an incomplete XML, lists its gaps and saves company settings", async () => {
  const posted = stub();
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: "Export" }));
  const dialog = await screen.findByRole("dialog");
  // Never a gate: the XML downloads anyway, and the button and an amber note say what is missing.
  const xml = await within(dialog).findByRole("button", { name: "BG415A XML · 2 values missing" });
  expect(within(dialog).getByRole("status")).toHaveTextContent(
    "2 values are missing. You can download the XML now; MISV will reject it until they are filled in.",
  );
  expect(within(dialog).queryByRole("alert")).not.toBeInTheDocument(); // XSD errors follow from the gaps
  fireEvent.click(xml);
  expect(assign).toHaveBeenCalledWith(expect.stringContaining("/api/packets/pkt-1/export/xml?"));
  expect(within(dialog).getByText("Gross mass · missing")).toBeInTheDocument();
  expect(within(dialog).getByText("MISV sender · missing")).toBeInTheDocument();
  // No LRN typed: the field shows the one the export proposes for this packet.
  expect(within(dialog).getByLabelText("LRN (local reference number)")).toHaveValue("260917DAI3F2A9C41B7");

  fireEvent.change(within(dialog).getByLabelText("MISV sender"), { target: { value: "Broker" } });
  fireEvent.click(within(dialog).getByRole("button", { name: "Save settings" }));
  await waitFor(() => expect(posted).toContainEqual({ lodging_office: "BG005800", sender: "Broker" }));

  const fix = within(dialog).getAllByRole("button", { name: "Go to field" });
  expect(fix).toHaveLength(1); // MISV settings are entered here, not in the draft
  fireEvent.click(fix[0] as HTMLElement);
  await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
});

test("HS suggestions for a line's code can be taken with one click", async () => {
  const posted = stub();
  renderWorkspace();
  await screen.findByText("TR-0412");
  fireEvent.click(within(screen.getByRole("table")).getByText("8481 80 81 90"));
  const list = await screen.findByRole("region", { name: "Suggested codes" });
  expect(within(list).getByText("In the draft")).toBeInTheDocument();
  expect(within(list).getByText("3 matching rulings")).toBeInTheDocument();
  expect(within(list).getByText("Sources: WCO EN 84.81")).toBeInTheDocument();
  fireEvent.click(within(list).getByRole("button", { name: "Use this" }));
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({
    kind: "SetValue", target: "lines[row-1].commodity_code", value: "8481808199", before: "8481808190",
  });  // prettier-ignore
});

test("the attention pane says how the draft was prepared", async () => {
  stub();
  renderWorkspace();
  const summary = await screen.findByText("How this draft was prepared");
  expect(screen.getByText("1 document · 1 field missing")).toBeInTheDocument();
  fireEvent.click(summary);
  const documents = screen.getByRole("region", { name: "Documents" });
  expect(within(documents).getByText("Invoice")).toBeInTheDocument();
  expect(within(documents).getByText("text layer")).toBeInTheDocument();
  expect(within(documents).getByText("p1–2")).toBeInTheDocument();
  const reference = screen.getByRole("region", { name: "Reference data" });
  expect(within(reference).getByText("1 Oct 2026")).toBeInTheDocument();
  expect(within(reference).getByText("USD · ECB · 24 Sept 2026")).toBeInTheDocument();
  expect(screen.getByText("invoice.v3:abc123")).toBeInTheDocument();
  expect(screen.getByText("claude-test")).toBeInTheDocument();
});

test("J selects and focuses the next finding, Enter keeps its value", async () => {
  const posted = stub();
  renderWorkspace();
  const header = await screen.findByRole("button", { name: /Line total differs/ });
  fireEvent.keyDown(window, { key: "j" });
  await waitFor(() => expect(header).toHaveFocus());
  expect(header).toHaveAttribute("aria-pressed", "true");
  fireEvent.keyDown(header, { key: "Enter" });
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({ kind: "AcceptFinding", target: "header.invoice_total", finding_id: "VAL-01:header.invoice_total" });
});

test("2 uses the second candidate; E edits; keys typed into a field are not shortcuts", async () => {
  const posted = stub();
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: /Packages and mass/ }));
  fireEvent.keyDown(window, { key: "2" });
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({ kind: "ChooseCandidate", target: "header.gross_mass_kg", observation_id: "o4", before: "1226.00" });

  fireEvent.keyDown(window, { key: "e" });
  const input = screen.getByLabelText("Value");
  await waitFor(() => expect(input).toHaveFocus());
  fireEvent.keyDown(input, { key: "j" });
  fireEvent.keyDown(input, { key: "1" });
  // J did not select a finding: the value stays selected, so the attention pane stays folded.
  expect(screen.getByRole("button", { name: "Show the attention pane" })).toBeInTheDocument();
  expect(posted).toHaveLength(1);
});

test("the inspector opens with a selected value, folds the attention pane, and closes with Escape or ×", async () => {
  stub();
  renderWorkspace();
  const tile = await screen.findByRole("button", { name: /Packages and mass/ });
  expect(screen.queryByRole("complementary", { name: "Where the value comes from" })).toBeNull();
  expect(screen.getByText("Select any value to see where it comes from")).toBeInTheDocument();

  fireEvent.click(tile);
  expect(screen.getByRole("complementary", { name: "Where the value comes from" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /Line total differs/ })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Show the attention pane" }));
  expect(screen.getByRole("button", { name: /Line total differs/ })).toBeInTheDocument();

  fireEvent.keyDown(window, { key: "Escape" });
  expect(screen.queryByRole("complementary", { name: "Where the value comes from" })).toBeNull();

  fireEvent.click(tile);
  fireEvent.click(screen.getByRole("button", { name: "Close (Esc)" }));
  expect(screen.queryByRole("complementary", { name: "Where the value comes from" })).toBeNull();
});

test("a selected finding keeps the attention pane open next to the inspector", async () => {
  stub();
  renderWorkspace();
  await screen.findByRole("button", { name: /Line total differs/ });
  fireEvent.keyDown(window, { key: "j" });
  expect(await screen.findByRole("complementary", { name: "Where the value comes from" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: /Line total differs/ })).toHaveAttribute("aria-pressed", "true");
  expect(screen.queryByRole("button", { name: "Show the attention pane" })).toBeNull();
});

test("? shows the shortcut list and Escape hides it", async () => {
  stub();
  renderWorkspace();
  await screen.findByText("TR-0412");
  fireEvent.keyDown(window, { key: "?" });
  const list = screen.getByRole("region", { name: "Keyboard shortcuts" });
  expect(within(list).getByText("Next / previous finding")).toBeInTheDocument();
  fireEvent.keyDown(window, { key: "Escape" });
  expect(screen.queryByRole("region", { name: "Keyboard shortcuts" })).not.toBeInTheDocument();
});

test("Enter value opens an editor on the card that sends SetValue", async () => {
  const posted = stub();
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: "Enter value" }));
  const popover = screen.getByRole("dialog", { name: "Invoice total" });
  const input = within(popover).getByLabelText("Invoice total");
  expect(input).toHaveValue("2,000.00");
  fireEvent.change(input, { target: { value: "1999.00" } });
  fireEvent.click(within(popover).getByRole("button", { name: "Save" }));
  await waitFor(() => expect(posted).toHaveLength(1));
  expect(posted[0]).toEqual({ kind: "SetValue", target: "header.invoice_total", value: "1999.00", before: "2000.00" });
  expect(screen.queryByRole("dialog", { name: "Invoice total" })).not.toBeInTheDocument();
});

test("the document list names each document's role and opens it large", async () => {
  stub();
  renderWorkspace();
  fireEvent.click(await screen.findByRole("button", { name: /1 document/ }));
  const list = screen.getByRole("dialog", { name: "Documents" });
  expect(within(list).getByText(/goods lines from here/)).toBeInTheDocument();
  fireEvent.click(within(list).getByRole("button", { name: "Open" }));
  const large = await screen.findByRole("dialog", { name: "Invoice" });
  expect(within(large).getByRole("figure", { name: "Invoice" })).toBeInTheDocument();
});

test("while files are read, each shows its progress", async () => {
  const processing = {
    ...VIEW,
    packet: { ...VIEW.packet, status: "processing" },
    files: [
      { sha256: SHA, filename: "invoice.pdf", status: "read" },
      { sha256: "b".repeat(64), filename: "cmr.pdf", status: "ok" },
    ],
  };
  stub();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
    if (path === "/api/auth/me") return json({ username: "broker", role: "admin", locale: "en" });
    if (path === "/api/meta") return json(META);
    if (path === "/api/packets/pkt-1") return json(processing);
    return new Response(null, { status: 404 });
  });  // prettier-ignore
  renderWorkspace();
  expect(await screen.findByText("1 of 2 files read")).toBeInTheDocument();
  expect(screen.getByText("cmr.pdf")).toBeInTheDocument();
  expect(screen.getByText("reading…")).toBeInTheDocument();
});

test("a document read again after a type change shows as reading", async () => {
  const view = structuredClone(VIEW) as PacketView;
  view.reading_documents = view.state.documents.map((document) => document.document_id);
  stub();
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const json = (body: unknown) => new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
    if (path === "/api/auth/me") return json({ username: "broker", role: "admin", locale: "en" });
    if (path === "/api/meta") return json(META);
    if (path === "/api/packets/pkt-1") return json(view);
    return new Response(null, { status: 404 });
  });  // prettier-ignore
  renderWorkspace();
  expect(await screen.findByText("Reading the documents…")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /1 document/ }));
  const list = screen.getByRole("dialog", { name: "Documents" });
  expect(within(list).getByText("Reading…")).toBeInTheDocument();
  expect(within(list).getByRole("combobox", { name: "Change document type" })).toBeDisabled();
});

test("a disagreement lists each document's reading, and field names show as labels", async () => {
  const view = structuredClone(VIEW) as PacketView;
  view.state.findings = [{
    finding_id: "MASS-01:header.gross_mass_kg", rule_id: "MASS-01", severity: "decision",
    targets: ["header.gross_mass_kg"], observation_ids: [], message_key: "workspace.finding.MASS-01",
    params: { values: "packing_list: 1226.00, commercial_invoice: 1230.00" }, actions: [],
    impact: "0.50", accepted: false,
  }, {
    finding_id: "PTY-01:header.invoice_total", rule_id: "PTY-01", severity: "check",
    targets: ["header.invoice_total"], observation_ids: [], message_key: "workspace.finding.PTY-01",
    params: { field: "invoice_total", value: "" }, actions: [], impact: "0", accepted: false,
  }];  // prettier-ignore
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    const body = path === "/api/auth/me" ? { username: "b", role: "admin", locale: "en" }
      : path === "/api/meta" ? META : view;  // prettier-ignore
    return new Response(JSON.stringify(body), { headers: { "content-type": "application/json" } });
  });
  renderWorkspace();
  const card = (await screen.findByRole("button", { name: /Gross mass differs/ })).closest("article") as HTMLElement;
  expect(within(card).getByText("Packing list")).toBeInTheDocument();
  expect(within(card).getByText("1,226 kg")).toBeInTheDocument();
  expect(within(card).queryByText(/packing_list/)).toBeNull();
  expect(screen.getByText(/^Invoice total: /)).toBeInTheDocument();
  expect(screen.queryByText(/invoice_total/)).toBeNull();
});
