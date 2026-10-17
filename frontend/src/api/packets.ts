/** Packet data hooks. Shapes come from the generated OpenAPI types. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { api } from "./client";
import type { components } from "./generated/schema";

export type PacketSummary = components["schemas"]["PacketSummary"];
export type PacketView = components["schemas"]["PacketView"];
export type CommandRequest = components["schemas"]["CommandRequest"];
export type Meta = components["schemas"]["Meta"];

const PACKETS = ["packets"] as const;
const packetKey = (id: string) => ["packets", id] as const;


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
  });
}

/**
 * Live fill (ARCHITECTURE.md §8): the server pushes `draft.updated` over server-sent events
 * and the packet is re-read; the browser never polls. A reconnect re-reads too, so an event
 * missed while disconnected is not lost.
 */
export function usePacketEvents(packetId: string) {
  const client = useQueryClient();
  useEffect(() => {
    if (typeof EventSource === "undefined") return;
    const source = new EventSource(`/api/packets/${encodeURIComponent(packetId)}/events`);
    let opened = false;
    const refresh = () => {
      void client.invalidateQueries({ queryKey: packetKey(packetId) });
      void client.invalidateQueries({ queryKey: PACKETS });
    };
    source.addEventListener("draft.updated", refresh);
    source.addEventListener("open", () => {
      if (opened) refresh();
      opened = true;
    });
    return () => source.close();
  }, [client, packetId]);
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
