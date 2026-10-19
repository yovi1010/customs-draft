/** The developer trace of a packet (ARCHITECTURE.md §10.2), admin only. */
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "./client";
import type { components } from "./generated/schema";

export type PacketTrace = components["schemas"]["PacketTrace"];
export type TracePage = components["schemas"]["TracePage"];
export type TraceLine = components["schemas"]["TraceLine"];

export class TraceForbidden extends Error {}

export function usePacketTrace(packetId: string) {
  return useQuery({
    queryKey: ["trace", packetId],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/debug/packets/{packet_id}", {
        params: { path: { packet_id: packetId } },
      });
      if (response.status === 403) throw new TraceForbidden("trace.forbidden");
      if (error || !data) throw new Error("trace.load");
      return data;
    },
    retry: false,
  });
}

export type PacketAttribution = components["schemas"]["PacketAttribution"];
export type Attribution = components["schemas"]["Attribution"];
export type AttributionReport = components["schemas"]["AttributionReport"];
export type AttributionCount = components["schemas"]["AttributionCount"];
export type ErrorCategory = components["schemas"]["ErrorCategory"];
export type SavedCase = components["schemas"]["SavedCase"];

/** Where each corrected value of a packet went wrong (ARCHITECTURE.md §10.2), admin only. */
export function usePacketAttribution(packetId: string) {
  return useQuery({
    queryKey: ["attribution", packetId],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/debug/packets/{packet_id}/attribution", {
        params: { path: { packet_id: packetId } },
      });
      if (response.status === 403) throw new TraceForbidden("attribution.forbidden");
      if (error || !data) throw new Error("attribution.load");
      return data;
    },
    retry: false,
  });
}

/** Counts per category and extractor version over the company's packets, admin only. */
export function useAttributionReport() {
  return useQuery({
    queryKey: ["attribution"],
    queryFn: async () => {
      const { data, error, response } = await api.GET("/api/debug/attribution");
      if (response.status === 403) throw new TraceForbidden("attribution.forbidden");
      if (error || !data) throw new Error("attribution.load");
      return data;
    },
    retry: false,
  });
}

/** Thrown when a corpus packet of that name already exists. */
export class TestCaseExists extends Error {}

/** "Save as test case": write the corrected packet as a draft corpus packet. */
export function useSaveTestCase(packetId: string) {
  return useMutation({
    mutationFn: async (name: string) => {
      const { data, error, response } = await api.POST("/api/debug/packets/{packet_id}/test-case", {
        params: { path: { packet_id: packetId } },
        body: { name },
      });
      if (response.status === 409) throw new TestCaseExists("test_case.exists");
      if (error || !data) throw new Error("test_case.save");
      return data;
    },
  });
}
