/** Export readiness and company MISV settings. Shapes come from the generated OpenAPI types. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { components } from "./generated/schema";

export type ExportReadiness = components["schemas"]["ExportReadiness"];
export type ExportGap = components["schemas"]["ExportGap"];
export type CompanySettings = components["schemas"]["CompanySettings"];
export type ExportKind = "pdf" | "xlsx" | "xml";
export type XmlPreview = components["schemas"]["XmlPreview"];
export type PreviewSection = components["schemas"]["PreviewSection"];
export type PreviewRow = components["schemas"]["PreviewRow"];

const SETTINGS = ["company", "settings"] as const;

export function exportUrl(packetId: string, kind: ExportKind, locale: string, lrn: string) {
  const query = new URLSearchParams({ locale });
  if (lrn) query.set("lrn", lrn);
  return `/api/packets/${encodeURIComponent(packetId)}/export/${kind}?${query.toString()}`;
}

export function useExportReadiness(packetId: string, lrn: string, enabled: boolean) {
  return useQuery({
    queryKey: ["export", packetId, lrn],
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/packets/{packet_id}/export", {
        params: { path: { packet_id: packetId }, query: lrn ? { lrn } : {} },
      });
      if (error || !data) throw new Error("export.load");
      return data;
    },
  });
}

/**
 * The XML as rows to review (DESIGN.md §5 Review XML). `revision` changes whenever the
 * packet does (a command, a live update), so the preview follows the draft; the previous
 * rows stay on screen while it reloads, so nothing moves under the user.
 */
export function useXmlPreview(packetId: string, lrn: string, revision: number) {
  return useQuery({
    queryKey: ["export", packetId, "preview", lrn, revision],
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/packets/{packet_id}/export/preview", {
        params: { path: { packet_id: packetId }, query: lrn ? { lrn } : {} },
      });
      if (error || !data) throw new Error("export.preview");
      return data;
    },
  });
}

export function useCompanySettings(enabled: boolean) {
  return useQuery({
    queryKey: SETTINGS,
    enabled,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/company/settings");
      if (error || !data) throw new Error("company.load");
      return data;
    },
  });
}

export function useSaveCompanySettings() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (settings: CompanySettings) => {
      const { data, error } = await api.PUT("/api/company/settings", { body: settings });
      if (error || !data) throw new Error("company.save");
      return data;
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: SETTINGS });
      void client.invalidateQueries({ queryKey: ["export"] });
    },
  });
}
