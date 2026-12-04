import { UnauthorizedApiError } from "@repo/api-client";
import { createFileRoute, Outlet, redirect } from "@tanstack/react-router";
import { AppShell } from "../features/app-shell/app-shell";
import { meQueryOptions } from "../features/auth/hooks/use-auth";

export const Route = createFileRoute("/_projects")({
  beforeLoad: async ({ context }) => {
    try {
      await context.queryClient.ensureQueryData(meQueryOptions);
    } catch (error) {
      if (error instanceof UnauthorizedApiError) throw redirect({ to: "/login" });
      throw error;
    }
  },
  component: () => (
    <AppShell>
      <Outlet />
    </AppShell>
  ),
});
