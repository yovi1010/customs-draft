import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type Me } from "../api/client";

const ME = ["auth", "me"] as const;

export class LoginError extends Error {
  constructor(readonly kind: "invalid" | "unavailable") {
    super(kind);
  }
}

/** The signed-in user, or null when there is no valid session. */
export function useMe() {
  return useQuery({
    queryKey: ME,
    queryFn: async (): Promise<Me | null> => {
      const { data, response } = await api.GET("/api/auth/me");
      if (response.status === 401) return null;
      if (!data) throw new Error(`auth/me failed: ${response.status}`);
      return data;
    },
    retry: false,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: { username: string; password: string }): Promise<Me> => {
      let result;
      try {
        result = await api.POST("/api/auth/login", { body });
      } catch {
        throw new LoginError("unavailable");
      }
      if (result.data) return result.data;
      throw new LoginError(result.response.status === 401 ? "invalid" : "unavailable");
    },
    onSuccess: (me) => client.setQueryData(ME, me),
  });
}

export function useLogout() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      await api.POST("/api/auth/logout");
    },
    onSettled: () => client.setQueryData(ME, null),
  });
}
