import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createBrowserRouter, RouterProvider } from "react-router";
import { DesignPage } from "../design/DesignPage";
import { I18nProvider } from "../i18n/i18n";

const queryClient = new QueryClient();

// Login and the Inbox arrive in S13.
const router = createBrowserRouter([
  { path: "/design", element: <DesignPage /> },
  { path: "*", element: <main data-testid="app-root" /> },
]);

export function App() {
  return (
    <I18nProvider>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </I18nProvider>
  );
}
