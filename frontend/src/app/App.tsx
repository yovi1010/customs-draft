import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createBrowserRouter, RouterProvider } from "react-router";
import { I18nProvider } from "../i18n/i18n";

const queryClient = new QueryClient();

// Screens are added in S12–S13 (login, Inbox, /design).
const router = createBrowserRouter([{ path: "*", element: <main data-testid="app-root" /> }]);

export function App() {
  return (
    <I18nProvider>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </I18nProvider>
  );
}
