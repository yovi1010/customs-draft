import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { I18nProvider } from "../i18n/i18n";
import { routes } from "./App";

type Reply = { status: number; body?: unknown };

/** Stub the API: path -> reply. Records the requests made. */
function stubApi(replies: Record<string, Reply | (() => Reply)>) {
  const calls: { method: string; path: string; body: string }[] = [];
  vi.stubGlobal("fetch", async (request: Request) => {
    const path = new URL(request.url).pathname;
    calls.push({ method: request.method, path, body: await request.clone().text() });
    const entry = replies[`${request.method} ${path}`];
    const reply = typeof entry === "function" ? entry() : (entry ?? { status: 404 });
    return new Response(reply.body === undefined ? null : JSON.stringify(reply.body), {
      status: reply.status,
      headers: { "content-type": "application/json" },
    });
  });
  return calls;
}

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <I18nProvider locale="en">
      <QueryClientProvider client={new QueryClient()}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </I18nProvider>,
  );
  return router;
}

const ME = { username: "broker", role: "admin", locale: "en" };

afterEach(() => vi.unstubAllGlobals());

test("an anonymous visitor is sent to the login page", async () => {
  stubApi({ "GET /api/auth/me": { status: 401 } });
  const router = renderAt("/design");
  expect(await screen.findByRole("heading", { name: "DocuAI" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/login");
});

test("wrong credentials show an error and keep the user on the login page", async () => {
  const calls = stubApi({
    "GET /api/auth/me": { status: 401 },
    "POST /api/auth/login": { status: 401, body: { detail: "auth.invalid" } },
  });
  renderAt("/login");
  fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "broker" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong password" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Username or password is not correct");
  expect(calls.find((c) => c.path === "/api/auth/login")?.body).toBe(
    JSON.stringify({ username: "broker", password: "wrong password" }),
  );
});

test("signing in opens the page the user asked for", async () => {
  let signedIn = false;
  stubApi({
    "GET /api/auth/me": () => (signedIn ? { status: 200, body: ME } : { status: 401 }),
    "POST /api/auth/login": () => {
      signedIn = true;
      return { status: 200, body: ME };
    },
  });
  const router = renderAt("/design");
  fireEvent.change(await screen.findByLabelText("Username"), { target: { value: "broker" } });
  fireEvent.change(screen.getByLabelText("Password"), { target: { value: "correct password" } });
  fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
  expect(await screen.findByRole("heading", { level: 1, name: "Design system" })).toBeInTheDocument();
  expect(router.state.location.pathname).toBe("/design");
});

test("dropping files on the Inbox creates a packet and opens it", async () => {
  const calls = stubApi({
    "GET /api/auth/me": { status: 200, body: ME },
    "GET /api/packets": { status: 200, body: [] },
    "POST /api/packets": { status: 201, body: { packet_id: "pkt-9" } },
  });
  const router = renderAt("/");
  expect(await screen.findByText("Drop a packet to start")).toBeInTheDocument();
  const files = [new File(["%PDF"], "invoice.pdf"), new File(["%PDF"], "cmr.pdf")];
  const dataTransfer = { types: ["Files"], files };
  fireEvent.dragEnter(window, { dataTransfer });
  expect(await screen.findByText("Drop to create a packet")).toBeInTheDocument();
  fireEvent.drop(window, { dataTransfer });
  await waitFor(() => expect(router.state.location.pathname).toBe("/packets/pkt-9"));
  expect(calls.some((c) => c.method === "POST" && c.path === "/api/packets")).toBe(true);
});

test("signing out returns to the login page", async () => {
  let signedIn = true;
  stubApi({
    "GET /api/auth/me": () => (signedIn ? { status: 200, body: ME } : { status: 401 }),
    "POST /api/auth/logout": () => {
      signedIn = false;
      return { status: 204 };
    },
  });
  const router = renderAt("/");
  fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
  await waitFor(() => expect(router.state.location.pathname).toBe("/login"));
});
