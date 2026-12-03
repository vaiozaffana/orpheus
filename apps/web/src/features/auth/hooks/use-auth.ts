import { queryOptions, useMutation, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { retryTransientRead } from "../../../queries";
import { authQueryKey } from "../query-keys";
import { getCurrentUser, login, logout, register } from "../services";

export const meQueryOptions = queryOptions({
  queryKey: [...authQueryKey, "me"],
  queryFn: ({ signal }) => getCurrentUser(signal),
  retry: retryTransientRead,
});

export function useLoginMutation() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: login,
    onSuccess: async () => {
      queryClient.clear();
      await navigate({ to: "/" });
    },
  });
}

export function useRegisterMutation() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: register,
    onSuccess: async () => {
      queryClient.clear();
      await navigate({ to: "/" });
    },
  });
}

export function useLogoutMutation() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: logout,
    onSuccess: async () => {
      queryClient.clear();
      await navigate({ to: "/login" });
    },
  });
}
