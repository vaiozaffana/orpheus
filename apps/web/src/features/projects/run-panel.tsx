import {
  assetDownloadUrl,
  changeRun,
  fetchLatestRun,
  preflightRun,
  runEventsUrl,
  startProductionRun,
  uploadProjectNarration,
} from "@repo/api-client";
import type { PreflightInput, ProductionRun } from "@repo/contracts/runs";
import { Input } from "@repo/ui/components/input";
import { Button } from "@repo/ui/components/button";
import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useEffect, useId, useState, type FormEvent } from "react";
import { apiClient } from "../../api";
import { retryTransientRead } from "../../queries";
import { aiError, aiMessage } from "../connections/connections-page";
import { connectionAvailability, connections } from "../connections/queries";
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
  language,
  duration,
}: {
  projectId: string;
  scriptRevisionId?: string;
  language: "id" | "en";
  duration: 30 | 60;
}) {
  const queryClient = useQueryClient();
  const fields = useId();
  const query = useQuery(latestRunOptions(projectId));
  const current = query.data;
  const access = useQuery(connectionAvailability);
  const [mode, setMode] = useState<"fixture" | "live">("fixture");
  const [narration, setNarration] = useState<"captions_only" | "uploaded">("captions_only");
  const bindings = useQuery({
    ...connections,
    enabled: mode === "live" && access.data?.privateAi === true,
  });
  const planners = bindings.data?.filter((item) => item.provider === "openai_compatible") ?? [];
  const harnesses =
    bindings.data?.filter((item) => item.provider === "codex" && item.status === "ready") ?? [];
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
    mutationFn: async ({ input, file }: { input: PreflightInput; file?: File }) => {
      if (file) {
        const uploaded = await uploadProjectNarration(apiClient, projectId, language, file);
        input.narrationAssetId = uploaded.id;
      }
      return preflightRun(apiClient, projectId, input);
    },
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
  const failure = query.error ?? prepare.error ?? start.error ?? update.error ?? bindings.error;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!scriptRevisionId) return;
    const data = new FormData(event.currentTarget);
    const file = data.get("narration");
    const input: PreflightInput = { scriptRevisionId, animationMode: "motion_graphics" };
    if (mode === "live") {
      input.planningConnectionId = String(data.get("planning"));
      input.executionConnectionId = String(data.get("harness"));
      input.maxPlanningTokens = Number(data.get("maxPlanningTokens"));
      input.maxHarnessCalls = Number(data.get("maxHarnessCalls"));
      input.maxHarnessSeconds = Number(data.get("maxHarnessSeconds"));
      input.acknowledgeProviderUsage = data.get("approve") === "on";
    }
    prepare.mutate({
      input,
      file: narration === "uploaded" && file instanceof File ? file : undefined,
    });
  }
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
                : current.errorCode
                  ? aiMessage(current.errorCode)
                  : "Cancel this run before preparing a new video."}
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
          <p className="text-sm">
            {prepare.data.paymentSource === "demo"
              ? "Fixture video · $0.00"
              : "BYOK planner and private Codex"}
            {" · "}
            {prepare.data.narration === "captions_only"
              ? "Captions only"
              : "Uploaded narration · Estimated caption timing"}
          </p>
          {prepare.data.maxPlanningTokens && (
            <p className="text-sm">
              Up to {prepare.data.maxPlanningTokens} planning tokens and{" "}
              {prepare.data.maxHarnessCalls} Codex calls within {prepare.data.maxHarnessSeconds}{" "}
              seconds of execution.
            </p>
          )}
          {prepare.data.warnings.map((warning) => (
            <p key={warning} className="text-sm">
              {warning}
            </p>
          ))}
          <Button
            className="justify-self-start"
            disabled={start.isPending}
            onClick={() => {
              if (prepare.data) start.mutate(prepare.data.planId);
            }}
          >
            Start production
          </Button>
          <Button
            className="justify-self-start"
            type="button"
            variant="ghost"
            onClick={() => {
              start.reset();
              prepare.reset();
            }}
          >
            Edit plan
          </Button>
        </div>
      ) : (
        <form onSubmit={submit} className="grid gap-3">
          <div className="grid gap-1 text-sm">
            <label htmlFor={`${fields}-style`}>Animation style</label>
            <select
              id={`${fields}-style`}
              className="h-9 rounded-md border bg-background px-2"
              defaultValue="motion_graphics"
            >
              <option value="motion_graphics">Motion graphics</option>
              <option disabled>Illustrated · Unavailable</option>
              <option disabled>Generative · Unavailable</option>
            </select>
          </div>
          {access.data?.privateAi && (
            <div className="grid gap-1 text-sm">
              <label htmlFor={`${fields}-mode`}>Production mode</label>
              <select
                id={`${fields}-mode`}
                className="h-9 rounded-md border bg-background px-2"
                value={mode}
                onChange={(event) => setMode(event.target.value === "live" ? "live" : "fixture")}
              >
                <option value="fixture">Fixture demo</option>
                <option value="live">Private Codex</option>
              </select>
            </div>
          )}
          {mode === "live" && (
            <div className="grid gap-2">
              <Link className="text-sm underline" to="/connections">
                Manage AI connections
              </Link>
              <div className="grid gap-1 text-sm">
                <label htmlFor={`${fields}-planner`}>Planning model</label>
                <select
                  id={`${fields}-planner`}
                  className="h-9 rounded-md border bg-background px-2"
                  name="planning"
                  required
                  defaultValue=""
                >
                  <option value="">Select a planning connection</option>
                  {planners.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name} · {item.modelId}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid gap-1 text-sm">
                <label htmlFor={`${fields}-harness`}>Execution harness</label>
                <select
                  id={`${fields}-harness`}
                  className="h-9 rounded-md border bg-background px-2"
                  name="harness"
                  required
                  defaultValue=""
                >
                  <option value="">Select a tested private Codex connection</option>
                  {harnesses.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid gap-2 sm:grid-cols-3">
                <label className="grid gap-1 text-sm">
                  Planning tokens
                  <Input
                    type="number"
                    name="maxPlanningTokens"
                    min={2048}
                    max={32768}
                    defaultValue={8192}
                    required
                  />
                </label>
                <label className="grid gap-1 text-sm">
                  Codex calls
                  <Input
                    type="number"
                    name="maxHarnessCalls"
                    min={1}
                    max={32}
                    defaultValue={16}
                    required
                  />
                </label>
                <label className="grid gap-1 text-sm">
                  Codex execution seconds
                  <Input
                    type="number"
                    name="maxHarnessSeconds"
                    min={10}
                    max={900}
                    defaultValue={600}
                    required
                  />
                </label>
              </div>
              <label className="flex items-start gap-2 text-sm">
                <input className="mt-1" type="checkbox" name="approve" required />
                I approve gateway usage with unknown cost and Codex subscription usage within the
                app limits.
              </label>
            </div>
          )}
          <div className="grid gap-1 text-sm">
            <label htmlFor={`${fields}-narration`}>Narration</label>
            <select
              id={`${fields}-narration`}
              className="h-9 rounded-md border bg-background px-2"
              value={narration}
              onChange={(event) =>
                setNarration(event.target.value === "uploaded" ? "uploaded" : "captions_only")
              }
            >
              <option value="captions_only">Captions only</option>
              <option value="uploaded">Upload narration</option>
            </select>
          </div>
          {narration === "uploaded" && (
            <label className="grid gap-1 text-sm">
              {duration}s WAV narration in {language === "id" ? "Indonesian" : "English"}
              <Input type="file" name="narration" accept=".wav,audio/wav" required />
            </label>
          )}
          <Button
            className="justify-self-start"
            type="submit"
            disabled={
              !scriptRevisionId ||
              query.isPending ||
              prepare.isPending ||
              (mode === "live" && (!planners.length || !harnesses.length))
            }
          >
            {mode === "fixture" ? "Prepare fixture video" : "Review production plan"}
          </Button>
        </form>
      )}
      {failure ? (
        <p role="alert" className="text-sm">
          {aiError(failure)}
        </p>
      ) : null}
    </section>
  );
}
