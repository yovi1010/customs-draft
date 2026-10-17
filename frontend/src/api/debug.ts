/** The developer trace of a packet (ARCHITECTURE.md §10.2), admin only. */
import { useQuery } from "@tanstack/react-query";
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
