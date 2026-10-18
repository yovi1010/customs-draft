/** Export readiness and company MISV settings. Shapes come from the generated OpenAPI types. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { components } from "./generated/schema";

export type ExportReadiness = components["schemas"]["ExportReadiness"];
export type ExportGap = components["schemas"]["ExportGap"];
export type CompanySettings = components["schemas"]["CompanySettings"];
export type ExportKind = "pdf" | "xlsx" | "xml";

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
