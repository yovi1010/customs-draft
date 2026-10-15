import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createBrowserRouter, RouterProvider } from "react-router";

const queryClient = new QueryClient();

// Screens are added in S12–S13 (login, Inbox, /design).
const router = createBrowserRouter([{ path: "*", element: <main data-testid="app-root" /> }]);

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  );
}
