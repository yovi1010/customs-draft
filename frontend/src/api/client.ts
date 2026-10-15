/** Typed API client. Shapes come from the generated OpenAPI types, never written by hand. */
import createClient from "openapi-fetch";
import type { components, paths } from "./generated/schema";

export type Me = components["schemas"]["MeResponse"];

export const api = createClient<paths>({
  baseUrl: typeof window === "undefined" ? "" : window.location.origin,
  credentials: "same-origin",
  // Resolved per call, so tests can stub the global fetch.
  fetch: (request) => globalThis.fetch(request),
});
