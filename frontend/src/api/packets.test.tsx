import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { usePacketEvents } from "./packets";

class FakeEventSource {
  static last: FakeEventSource | null = null;
  readonly listeners = new Map<string, () => void>();
  closed = false;
  constructor(readonly url: string) {
    FakeEventSource.last = this;
  }
  addEventListener(name: string, listener: () => void) {
    this.listeners.set(name, listener);
  }
  close() {
    this.closed = true;
  }
  emit(name: string) {
    this.listeners.get(name)?.();
  }
}

test("draft.updated and reconnects re-read the packet; the stream closes on leave", () => {
  vi.stubGlobal("EventSource", FakeEventSource);
  const client = new QueryClient();
  const invalidate = vi.spyOn(client, "invalidateQueries");
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  const { unmount } = renderHook(() => usePacketEvents("pkt-1"), { wrapper });
  const source = FakeEventSource.last;
  expect(source?.url).toBe("/api/packets/pkt-1/events");

  source?.emit("open"); // the first connection: the query is already loading
  expect(invalidate).not.toHaveBeenCalled();
  source?.emit("draft.updated");
  expect(invalidate).toHaveBeenCalledWith({ queryKey: ["packets", "pkt-1"] });
  invalidate.mockClear();
  source?.emit("open"); // a reconnect: anything missed is re-read
  expect(invalidate).toHaveBeenCalledWith({ queryKey: ["packets", "pkt-1"] });

  unmount();
  expect(source?.closed).toBe(true);
  vi.unstubAllGlobals();
});
