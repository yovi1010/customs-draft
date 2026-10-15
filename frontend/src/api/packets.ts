/** Packet data hooks. Shapes come from the generated OpenAPI types. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type { components } from "./generated/schema";

export type PacketSummary = components["schemas"]["PacketSummary"];
export type PacketView = components["schemas"]["PacketView"];
export type CommandRequest = components["schemas"]["CommandRequest"];
export type Meta = components["schemas"]["Meta"];

const PACKETS = ["packets"] as const;
const packetKey = (id: string) => ["packets", id] as const;

// Until the SSE stream exists (it needs Postgres LISTEN/NOTIFY, docs/open-inputs.md), a
// packet that is still being read is re-fetched. This is a tracked deviation from §8.
const PROCESSING_REFETCH_MS = 2000;

export function usePackets() {
  return useQuery({
    queryKey: PACKETS,
    queryFn: async () => {
      const { data, error } = await api.GET("/api/packets");
      if (error || !data) throw new Error("packets.load");
      return data;
    },
  });
}

export function usePacket(packetId: string) {
  return useQuery({
    queryKey: packetKey(packetId),
    queryFn: async () => {
      const { data, error } = await api.GET("/api/packets/{packet_id}", {
        params: { path: { packet_id: packetId } },
      });
      if (error || !data) throw new Error("packet.load");
      return data;
    },
    refetchInterval: (query) =>
      query.state.data?.packet.status === "processing" ? PROCESSING_REFETCH_MS : false,
  });
}

export function useMeta() {
  return useQuery({
    queryKey: ["meta"],
    queryFn: async () => {
      const { data, error } = await api.GET("/api/meta");
      if (error || !data) throw new Error("meta.load");
      return data;
    },
    staleTime: Infinity,
  });
}

export function useUploadPacket() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (files: File[]) => {
      const form = new FormData();
      for (const file of files) form.append("files", file, file.name);
      const response = await globalThis.fetch(
        new Request(`${window.location.origin}/api/packets`, {
          method: "POST",
          body: form,
          credentials: "same-origin",
        }),
      );
      if (!response.ok) throw new Error(`upload failed: ${response.status}`);
      const created = (await response.json()) as components["schemas"]["PacketCreated"];
      return created.packet_id;
    },
    onSuccess: () => client.invalidateQueries({ queryKey: PACKETS }),
  });
}

/** Append a command; the response is the newly projected packet, so the draft updates at once. */
export function useCommand(packetId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (command: CommandRequest) => {
      const { data, error } = await api.POST("/api/packets/{packet_id}/commands", {
        params: { path: { packet_id: packetId } },
        body: command,
      });
      if (error || !data) throw new Error("command.failed");
      return data;
    },
    onSuccess: (view) => client.setQueryData(packetKey(packetId), view),
  });
}
