import { fetchDiscovery, generateScript, selectTopic, startResearch } from "@repo/api-client";
import {
  categorySchema,
  searchModeSchema,
  type Evidence,
  type ScriptDraft,
} from "@repo/contracts/discovery";
import type { ProjectDetail } from "@repo/contracts/projects";
import { Button } from "@repo/ui/components/button";
import { Input } from "@repo/ui/components/input";
import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { apiClient } from "../../api";
import { retryTransientRead } from "../../queries";
import { connections } from "../connections/queries";
import { projectQuery } from "./queries";

const selectStyle = "h-9 rounded-md border bg-background px-2 text-sm";
const categoryLabels = {
  trending: "Trending",
  emerging: "Emerging",
  underrated: "Underrated",
  evergreen: "Evergreen",
};
const providerLabels = { fixture: "Fixture (offline)", tavily: "Tavily", exa: "Exa", auto: "Auto" };

function pending(status?: string) {
  return status === "queued" || status === "running";
}

export function discoveryQuery(projectId: string) {
  return queryOptions({
    queryKey: ["discovery", projectId],
    queryFn: ({ signal }) => fetchDiscovery(apiClient, projectId, signal),
    retry: retryTransientRead,
    refetchInterval: ({ state }) =>
      pending(state.data?.research?.status) || pending(state.data?.script?.status) ? 1500 : false,
  });
}

export function Sources({ sources }: { sources: Evidence[] }) {
  if (!sources.length) return null;
  return (
    <ul aria-label="Sources" className="grid gap-2 text-sm">
      {sources.map((source) => (
        <li key={source.id} className="grid gap-1">
          <a
            className="break-words underline"
            href={source.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            {source.title}
          </a>
          <span className="text-muted-foreground">
            {providerLabels[source.provider]} ·{" "}
            {source.publishedAt
              ? `Published ${source.publishedAt}`
              : "Publication date unavailable"}{" "}
            · Retrieved {new Date(source.retrievedAt).toLocaleString()}
          </span>
        </li>
      ))}
    </ul>
  );
}

function OperationStatus({
  operation,
}: {
  operation?: { status: string; errorCode: string | null } | null;
}) {
  if (!operation || operation.status === "succeeded") return null;
  return (
    <p role="status" className="text-sm">
      {pending(operation.status)
        ? "Working…"
        : operation.status === "needs_action"
          ? "The provider outcome is unknown. Check provider usage before starting a new request."
          : `Could not complete the request (${operation.errorCode?.replaceAll("_", " ") ?? "operation failed"}).`}
    </p>
  );
}

export function Discover({ project, onSelect }: { project: ProjectDetail; onSelect: () => void }) {
  const client = useQueryClient();
  const lookup = discoveryQuery(project.id);
  const { data, error } = useQuery(lookup);
  const [mode, setMode] = useState<keyof typeof providerLabels>("fixture");
  const search = useMutation({
    mutationFn: (input: { search: Parameters<typeof startResearch>[2]; key: string }) =>
      startResearch(apiClient, project.id, input.search, input.key),
    onSettled: () => client.invalidateQueries({ queryKey: lookup.queryKey }),
  });
  const select = useMutation({
    mutationFn: (input: Parameters<typeof selectTopic>[2]) =>
      selectTopic(apiClient, project.id, input),
    onSuccess: (selectedTopic) => {
      client.setQueryData(projectQuery(project.id).queryKey, (previous) => ({
        ...(previous ?? project),
        selectedTopic,
      }));
      onSelect();
    },
  });
  const operation = data?.research;
  const providers = data?.providers ?? [];
  const searchError = search.error ?? select.error ?? error;
  const busy = search.isPending || pending(operation?.status);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const fallback = form.has("fallback");
    const input: Parameters<typeof startResearch>[2] = {
      category: categorySchema.parse(form.get("category")),
      query: String(form.get("query")),
      provider: mode,
      approveUsage: form.has("approve"),
      allowFallback: fallback,
      maxRequests: fallback ? 2 : 1,
    };
    const previous =
      search.error &&
      retryTransientRead(0, search.error) &&
      JSON.stringify(search.variables?.search) === JSON.stringify(input)
        ? search.variables
        : null;
    search.mutate({ key: previous?.key ?? crypto.randomUUID(), search: input });
  }

  return (
    <section className="grid gap-5 rounded-lg border p-5" aria-labelledby="discover-heading">
      <h2 id="discover-heading" className="text-lg font-semibold">
        Find a topic
      </h2>
      {project.selectedTopic ? (
        <p className="text-sm">Selected topic · {project.selectedTopic.title}</p>
      ) : null}
      <form className="grid gap-3" onSubmit={submit}>
        <label className="grid gap-1 text-sm font-medium">
          Research query
          <Input name="query" maxLength={300} required={mode !== "fixture"} />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm font-medium">
            Category
            <select className={selectStyle} name="category" defaultValue="evergreen">
              {Object.entries(categoryLabels).map(([value, label]) => (
                <option value={value} key={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label className="grid gap-1 text-sm font-medium">
            Search provider
            <select
              className={selectStyle}
              value={mode}
              onChange={(event) => setMode(searchModeSchema.parse(event.target.value))}
            >
              {[
                "fixture" as const,
                ...providers,
                ...(providers.length === 2 ? ["auto" as const] : []),
              ].map((value) => (
                <option key={value} value={value}>
                  {providerLabels[value]}
                </option>
              ))}
            </select>
          </label>
        </div>
        {mode !== "fixture" ? (
          <label className="flex items-start gap-2 text-sm">
            <input name="approve" type="checkbox" required />
            Approve paid search
          </label>
        ) : null}
        {mode === "auto" && providers.length === 2 ? (
          <label className="flex items-start gap-2 text-sm">
            <input name="fallback" type="checkbox" />
            Allow one fallback request if the first provider is rate limited or has fewer than two
            sources
          </label>
        ) : null}
        <Button className="justify-self-start" disabled={busy}>
          Find topics
        </Button>
      </form>
      {searchError ? <p role="alert">{searchError.message}</p> : null}
      <OperationStatus operation={operation} />
      {operation?.result ? (
        <div className="grid gap-3">
          <p className="text-sm font-medium">
            {operation.result.mode === "fixture"
              ? "Offline example results"
              : "Live research results"}
          </p>
          <p className="text-sm text-muted-foreground">
            Search path ·{" "}
            {operation.result.attemptedProviders
              .map((provider) => providerLabels[provider])
              .join(", ")}
          </p>
          {operation.result.warnings.map((warning) => (
            <p key={warning} className="text-sm">
              {warning.replaceAll("_", " ")}
            </p>
          ))}
          {operation.result.topics.length === 0 ? (
            <p className="text-sm">No sources found. Try another query or enter a topic below.</p>
          ) : null}
          {operation.result.topics.map((topic) => (
            <article key={topic.id} className="grid gap-2 rounded-md border p-4">
              <h3 className="font-semibold">{topic.title}</h3>
              <p className="text-sm text-muted-foreground">
                {categoryLabels[topic.suggestedCategory]}{" "}
                {topic.category === "candidate" ? "candidate" : ""} · {topic.confidence} confidence
                · {topic.whyNow}
              </p>
              {topic.summary ? <p className="text-sm">{topic.summary}</p> : null}
              <p className="text-sm text-muted-foreground">{topic.scoreExplanation}</p>
              <Sources sources={topic.sources} />
              <Button
                className="justify-self-start"
                variant="outline"
                disabled={select.isPending}
                onClick={() => select.mutate({ researchId: operation.id, topicId: topic.id })}
              >
                Use topic
              </Button>
            </article>
          ))}
        </div>
      ) : null}
      <form
        className="grid gap-3 border-t pt-4"
        onSubmit={(event) => {
          event.preventDefault();
          select.mutate({ title: String(new FormData(event.currentTarget).get("title")).trim() });
        }}
      >
        <label className="grid gap-1 text-sm font-medium">
          Manual topic
          <Input name="title" required maxLength={180} />
        </label>
        <Button variant="outline" className="justify-self-start" disabled={select.isPending}>
          Use manual topic
        </Button>
      </form>
    </section>
  );
}

export function ScriptGenerator({
  project,
  onDraft,
}: {
  project: ProjectDetail;
  onDraft: (draft: ScriptDraft, id: string) => void;
}) {
  const client = useQueryClient();
  const query = discoveryQuery(project.id);
  const { data, error } = useQuery(query);
  const [live, setLive] = useState(false);
  const planners = useQuery({ ...connections, enabled: data?.livePlanning === true && live });
  const generate = useMutation({
    mutationFn: ({ connection, key }: { connection?: string; key: string }) =>
      generateScript(apiClient, project.id, connection, key),
    onSettled: () => client.invalidateQueries({ queryKey: query.queryKey }),
  });
  const operation = data?.script;
  const draft = operation?.result;
  if (!project.selectedTopic)
    return (
      <p className="text-sm">
        Choose a topic in Discover to generate a draft, or write a script below.
      </p>
    );
  const failure = error ?? generate.error ?? planners.error;

  return (
    <section className="grid gap-3 rounded-lg border p-5" aria-labelledby="draft-heading">
      <h2 id="draft-heading" className="text-lg font-semibold">
        Generate a draft
      </h2>
      <p className="text-sm">
        {project.selectedTopic.title} · {project.language === "id" ? "Indonesian" : "English"} ·{" "}
        {project.durationSeconds}s video
      </p>
      <form
        className="grid gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          const connection = values.get("planner");
          if (live && (typeof connection !== "string" || !connection || !values.has("approve")))
            return;
          const selected = live ? String(connection) : undefined;
          const previous =
            generate.error &&
            retryTransientRead(0, generate.error) &&
            generate.variables?.connection === selected
              ? generate.variables
              : null;
          generate.mutate({ connection: selected, key: previous?.key ?? crypto.randomUUID() });
        }}
      >
        {data?.livePlanning ? (
          <label className="flex gap-2 text-sm">
            <input
              type="checkbox"
              checked={live}
              onChange={(event) => setLive(event.target.checked)}
            />
            Use a live planning connection
          </label>
        ) : null}
        {live ? (
          <>
            <label className="grid gap-1 text-sm font-medium">
              Script planner
              <select name="planner" className={selectStyle} defaultValue="" required>
                <option value="">Choose a connection</option>
                {planners.data
                  ?.filter((item) => item.provider === "openai_compatible")
                  .map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="flex gap-2 text-sm">
              <input type="checkbox" name="approve" required />
              Approve one paid planning call (up to 1,000 output tokens)
            </label>
          </>
        ) : null}
        <Button
          className="justify-self-start"
          disabled={generate.isPending || pending(operation?.status)}
        >
          {live ? "Generate live draft" : "Generate offline draft"}
        </Button>
      </form>
      {failure ? <p role="alert">{failure.message}</p> : null}
      <OperationStatus operation={operation} />
      {draft && operation ? (
        <div className="grid gap-2 border-t pt-3">
          <p className="text-sm font-medium">
            {draft.title} · {draft.mode === "fixture" ? "Offline draft" : "Live draft"} · about{" "}
            {draft.estimatedDurationSeconds}s narration
          </p>
          <DraftSources draft={draft} />
          {draft.warnings.map((warning) => (
            <p key={warning} className="text-sm">
              {warning}
            </p>
          ))}
          <Button
            className="justify-self-start"
            variant="outline"
            onClick={() => onDraft(draft, operation.id)}
          >
            Load draft into editor
          </Button>
        </div>
      ) : null}
    </section>
  );
}

export function DraftSources({ draft }: { draft: ScriptDraft }) {
  return (
    <>
      <Sources sources={draft.sources} />
      {draft.claims.map((claim, index) => (
        <p key={index} className="text-sm">
          {claim.text} ·{" "}
          {claim.sourceIds
            .map((id) => draft.sources.find((source) => source.id === id)?.title)
            .join(", ")}
        </p>
      ))}
    </>
  );
}
