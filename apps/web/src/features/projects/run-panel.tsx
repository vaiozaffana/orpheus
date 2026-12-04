import {
  assetDownloadUrl,
  changeRun,
  fetchLatestRun,
  preflightRun,
  runEventsUrl,
  startProductionRun,
} from "@repo/api-client";
import type { ProductionRun } from "@repo/contracts/runs";
import { Button } from "@repo/ui/components/button";
import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { apiClient } from "../../api";
import { retryTransientRead } from "../../queries";
import { projectQuery } from "./queries";

const liveStatuses = new Set(["queued", "running", "cancelling"]);
const events = [
  "run.status",
  "stage.started",
  "scene.completed",
  "progress",
  "run.needs_action",
  "run.completed",
  "run.failed",
  "run.cancelled",
];

function latestRunOptions(projectId: string) {
  return queryOptions({
    queryKey: ["projects", projectId, "latest-run"],
    queryFn: ({ signal }) => fetchLatestRun(apiClient, projectId, signal),
    refetchInterval: (query) =>
      query.state.data && liveStatuses.has(query.state.data.status) ? 3000 : false,
    retry: retryTransientRead,
  });
}

export function RunPanel({
  projectId,
  scriptRevisionId,
}: {
  projectId: string;
  scriptRevisionId?: string;
}) {
  const queryClient = useQueryClient();
  const query = useQuery(latestRunOptions(projectId));
  const current = query.data;
  const streamingId = current && liveStatuses.has(current.status) ? current.runId : undefined;
  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: projectQuery(projectId).queryKey });

  useEffect(() => {
    if (!streamingId) return;
    const { queryKey } = latestRunOptions(projectId);
    const saved = queryClient.getQueryData<ProductionRun | null>(queryKey);
    const source = new EventSource(runEventsUrl(apiClient, streamingId, saved?.lastEventSeq ?? 0), {
      withCredentials: true,
    });
    const update = () => {
      void queryClient.invalidateQueries({ queryKey: projectQuery(projectId).queryKey });
    };
    for (const event of events) source.addEventListener(event, update);
    return () => source.close();
  }, [projectId, queryClient, streamingId]);

  const prepare = useMutation({
    mutationFn: (revisionId: string) => preflightRun(apiClient, projectId, revisionId),
  });
  const start = useMutation({
    mutationFn: (planId: string) => startProductionRun(apiClient, projectId, planId),
    onSuccess: async () => {
      prepare.reset();
      await refresh();
    },
  });
  const update = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "cancel" | "resume" }) =>
      changeRun(apiClient, id, action),
    onSuccess: refresh,
  });
  const failure = query.error ?? prepare.error ?? start.error ?? update.error;
  const needsAction = current?.status === "needs_action";

  return (
    <section className="grid gap-3 rounded-lg border p-5" aria-labelledby="production-heading">
      <h2 id="production-heading" className="text-lg font-semibold">
        Video production
      </h2>
      {current ? (
        <div className="grid gap-2" aria-live="polite">
          <p className="text-sm capitalize">
            {current.status.replaceAll("_", " ")}
            {current.stage ? ` · ${current.stage}` : ""} · {current.progress}%
          </p>
          <progress
            className="w-full"
            max={100}
            value={current.progress}
            aria-label="Video progress"
          />
          {needsAction ? (
            <p className="text-sm">
              {current.canResume
                ? "Resume to retry from the saved scenes."
                : "This run has reached its retry limit. Cancel it to start a new video."}
            </p>
          ) : null}
          {current.assetId ? (
            <a className="text-sm underline" href={assetDownloadUrl(apiClient, current.assetId)}>
              Download video
            </a>
          ) : null}
        </div>
      ) : null}
      {current && (streamingId || needsAction) ? (
        <div className="flex flex-wrap gap-2">
          {current.canResume ? (
            <Button
              disabled={update.isPending}
              onClick={() => update.mutate({ id: current.runId, action: "resume" })}
            >
              Resume production
            </Button>
          ) : null}
          <Button
            variant="outline"
            disabled={update.isPending || current.status === "cancelling"}
            onClick={() => update.mutate({ id: current.runId, action: "cancel" })}
          >
            Cancel production
          </Button>
        </div>
      ) : prepare.data ? (
        <div className="grid gap-2">
          <p className="text-sm">Fixture video · Captions only · $0.00</p>
          <Button
            className="justify-self-start"
            disabled={start.isPending}
            onClick={() => {
              if (prepare.data) start.mutate(prepare.data.planId);
            }}
          >
            Start production
          </Button>
        </div>
      ) : (
        <Button
          className="justify-self-start"
          disabled={!scriptRevisionId || query.isPending || prepare.isPending}
          onClick={() => {
            if (scriptRevisionId) prepare.mutate(scriptRevisionId);
          }}
        >
          Prepare fixture video
        </Button>
      )}
      {failure ? (
        <p role="alert" className="text-sm">
          {failure.message}
        </p>
      ) : null}
    </section>
  );
}
