import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";
import { createBrowserRouter, RouterProvider, type RouteObject } from "react-router";
import { LoginPage } from "../auth/LoginPage";
import { AttributionPage } from "../debug/AttributionPage";
import { DebugPage } from "../debug/DebugPage";
import { DesignPage } from "../design/DesignPage";
import { I18nProvider } from "../i18n/i18n";
import { InboxPage } from "../inbox/InboxPage";
import { WorkspacePage } from "../workspace/WorkspacePage";
import { AppShell } from "./AppShell";
import { RequireAuth } from "./RequireAuth";

export const routes: RouteObject[] = [
  { path: "/login", element: <LoginPage /> },
  {
    element: (
      <RequireAuth>
        <AppShell />
      </RequireAuth>
    ),
    children: [
      { path: "/", element: <InboxPage /> },
      { path: "/design", element: <DesignPage /> },
      { path: "/packets/:packetId", element: <WorkspacePage /> },
      { path: "/debug/packets/:packetId", element: <DebugPage /> },
      { path: "/debug/attribution", element: <AttributionPage /> },
    ],
  },
];

export function App() {
  const [queryClient] = useState(() => new QueryClient());
  const [router] = useState(() => createBrowserRouter(routes));
  return (
    <I18nProvider>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </I18nProvider>
  );
}
