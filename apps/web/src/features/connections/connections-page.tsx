import {
  ApiRequestError,
  disconnectConnection,
  discoverConnectionModels,
  probeConnection,
  saveConnection,
  updateConnection,
} from "@repo/api-client";
import { planningConnectionSchema, type AiConnection } from "@repo/contracts/connections";
import { Button } from "@repo/ui/components/button";
import { Input } from "@repo/ui/components/input";
import { Label } from "@repo/ui/components/label";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useId, useState, type FormEvent } from "react";
import { apiClient } from "../../api";
import { connectionAvailability, connections } from "./queries";

const guidance: Record<string, string> = {
  configured: "Configured. Test the connection to check access.",
  reachable: "Gateway reachable. Generation is checked on the first approved run.",
  generation_verified: "Generation verified.",
  ready: "Signed in to the private Codex runner.",
  codex_auth_required: "Sign in with ChatGPT inside the private Codex runner and test again.",
  codex_quota_exhausted: "Codex is at its usage limit. Check your ChatGPT plan.",
  codex_unavailable: "The private Codex runner is unavailable. Check the runner service.",
  codex_binding_unavailable: "Bind the current private Codex runner in AI connections.",
  codex_isolation_required: "Check the private runner socket permissions and isolation.",
  codex_version_unsupported: "Install the pinned Codex version in the private runner.",
  codex_budget_exhausted: "The approved Codex call or time limit was reached.",
  planning_auth_required: "The gateway rejected the API key. Rotate the key and test again.",
  planning_permission_denied: "The gateway denied access. Check model and API key permissions.",
  planning_quota_exhausted: "The planning gateway reported a usage or rate limit.",
  planning_key_reentry_required: "Enter an API key when changing the base URL.",
  planning_endpoint_not_approved: "Ask the operator to approve this HTTPS gateway and API prefix.",
  planning_endpoint_not_public: "The gateway DNS response included an unavailable address.",
  planning_budget_exhausted: "The approved planning token limit was reached.",
  codex_needs_replan: "Codex requested a creative change. Update the script and review a new plan.",
  live_outcome_unknown:
    "Provider usage is uncertain. Check the provider before approving a new run.",
  codex_outcome_unknown: "Codex usage is uncertain. Check the provider before approving a new run.",
  planning_outcome_unknown:
    "Planner usage is uncertain. Check the provider before approving a new run.",
  planning_timeout: "The gateway timed out. Check provider usage before approving a new run.",
  narration_timing_mismatch: "Use a narration file matching the selected video duration.",
  narration_language_mismatch: "Select narration in the project's language.",
  stale_preflight: "The script, settings, or AI connection changed. Prepare a new plan.",
  owner_capacity_reached:
    "This account has active work. Wait for it to finish or cancel it before trying again.",
  rate_limited: "Too many requests. Wait before trying again.",
  render_failed: "Video rendering failed. Check the renderer and resume when it is ready.",
  render_timeout: "Video rendering timed out. Check the renderer and resume when it is ready.",
  render_quality_failed: "The output failed video validation. Resume to render it again.",
};

export function aiMessage(code: string) {
  return guidance[code] ?? code.replaceAll("_", " ");
}

export function aiError(error: Error) {
  if (error instanceof ApiRequestError) {
    const detail = error.details;
    if (detail && typeof detail === "object" && "code" in detail && typeof detail.code === "string")
      return aiMessage(detail.code);
    const code = typeof detail === "string" ? detail : error.code;
    if (code && guidance[code]) return aiMessage(code);
  }
  return error.message;
}

export function ConnectionsPage() {
  const client = useQueryClient();
  const access = useQuery(connectionAvailability);
  const list = useQuery({ ...connections, enabled: access.data?.privateAi === true });
  const [editing, setEditing] = useState<AiConnection>();
  const refresh = () => client.invalidateQueries({ queryKey: ["connections", "list"] });
  const bind = useMutation({
    mutationFn: () => saveConnection(apiClient, { provider: "codex" }),
    onSuccess: refresh,
  });
  const probe = useMutation({
    mutationFn: (id: string) => probeConnection(apiClient, id),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: string) => disconnectConnection(apiClient, id),
    onSuccess: refresh,
  });
  const error = access.error ?? list.error ?? bind.error ?? probe.error ?? remove.error;
  const codex = list.data?.some(
    (item) => item.provider === "codex" && item.status !== "codex_binding_unavailable",
  );

  return (
    <div className="grid max-w-3xl gap-5">
      <h1 className="text-3xl font-semibold">AI connections</h1>
      {access.isPending && <p role="status">Checking access…</p>}
      {access.data && !access.data.privateAi && (
        <p>Live AI is available to the private installation operator.</p>
      )}
      {access.data?.privateAi && (
        <>
          {access.data.codexConfigured && !codex && (
            <Button
              className="justify-self-start"
              disabled={bind.isPending}
              onClick={() => bind.mutate()}
            >
              Bind private Codex
            </Button>
          )}
          {list.data?.map((item) => (
            <section key={item.id} className="grid gap-2 rounded-lg border p-4">
              <h2 className="font-semibold">{item.name}</h2>
              <p className="text-sm">
                {item.provider === "codex" ? "Codex · ChatGPT sign-in" : item.modelId}
              </p>
              <p role="status" className="text-sm text-muted-foreground">
                {aiMessage(item.status)}
              </p>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="outline"
                  disabled={probe.isPending}
                  onClick={() => probe.mutate(item.id)}
                >
                  Test connection
                </Button>
                {item.provider === "openai_compatible" && (
                  <Button variant="outline" onClick={() => setEditing(item)}>
                    Edit or rotate key
                  </Button>
                )}
                <Button
                  variant="ghost"
                  disabled={remove.isPending}
                  onClick={() => {
                    if (window.confirm(`Disconnect ${item.name}?`)) remove.mutate(item.id);
                  }}
                >
                  Disconnect
                </Button>
              </div>
            </section>
          ))}
          <PlanningForm
            key={editing?.id ?? "new"}
            connection={editing}
            onDone={async () => {
              setEditing(undefined);
              await refresh();
            }}
            onCancel={() => setEditing(undefined)}
          />
        </>
      )}
      {error && <p role="alert">{aiError(error)}</p>}
    </div>
  );
}

function PlanningForm({
  connection,
  onDone,
  onCancel,
}: {
  connection?: AiConnection;
  onDone: () => Promise<void>;
  onCancel: () => void;
}) {
  const id = useId();
  const discover = useMutation({
    mutationFn: (connectionId: string) => discoverConnectionModels(apiClient, connectionId),
  });
  const [saving, setSaving] = useState(false);
  const [failure, setFailure] = useState<Error>();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const field = (name: string) => String(data.get(name) ?? "").trim();
    const apiKey = field("apiKey");
    const password = form.elements.namedItem("apiKey");
    if (password instanceof HTMLInputElement) password.value = "";
    setSaving(true);
    setFailure(undefined);
    try {
      const common = {
        name: field("name"),
        baseUrl: field("baseUrl"),
        modelId: field("modelId"),
        outputFormat: planningConnectionSchema.shape.outputFormat.parse(field("outputFormat")),
        tokenLimitField: planningConnectionSchema.shape.tokenLimitField.parse(
          field("tokenLimitField"),
        ),
      };
      if (connection) {
        await updateConnection(apiClient, connection.id, {
          ...common,
          apiKey: apiKey || undefined,
        });
      } else {
        await saveConnection(apiClient, { ...common, provider: "openai_compatible", apiKey });
      }
      form.reset();
      await onDone();
    } catch (error) {
      setFailure(error instanceof Error ? error : new Error("Failed to save the connection."));
    } finally {
      setSaving(false);
    }
  }
  const problem = failure ?? discover.error;

  return (
    <form className="grid gap-3 rounded-lg border p-4" onSubmit={(event) => void submit(event)}>
      <h2 className="font-semibold">
        {connection ? "Edit planning connection" : "Add planning connection"}
      </h2>
      <Label htmlFor={`${id}-name`}>Connection name</Label>
      <Input
        id={`${id}-name`}
        name="name"
        defaultValue={connection?.name}
        required
        maxLength={100}
      />
      <Label htmlFor={`${id}-url`}>HTTPS base URL including API prefix</Label>
      <Input
        id={`${id}-url`}
        name="baseUrl"
        type="url"
        defaultValue={connection?.baseUrl ?? ""}
        required
      />
      <Label htmlFor={`${id}-model`}>Model ID</Label>
      <Input
        id={`${id}-model`}
        name="modelId"
        list={`${id}-models`}
        defaultValue={connection?.modelId ?? ""}
        required
      />
      <datalist id={`${id}-models`}>
        {discover.data?.map((model) => (
          <option key={model} value={model} />
        ))}
      </datalist>
      {connection && (
        <Button
          className="justify-self-start"
          type="button"
          variant="outline"
          disabled={discover.isPending}
          onClick={() => discover.mutate(connection.id)}
        >
          Discover models
        </Button>
      )}
      {discover.data === null && (
        <p role="status">Model discovery is unavailable. Enter the model ID manually.</p>
      )}
      <Label htmlFor={`${id}-key`}>API key {connection && "(enter to rotate)"}</Label>
      <Input
        id={`${id}-key`}
        name="apiKey"
        type="password"
        autoComplete="new-password"
        required={!connection}
      />
      <Label htmlFor={`${id}-format`}>Gateway output format</Label>
      <select
        id={`${id}-format`}
        name="outputFormat"
        className="h-9 rounded-md border bg-background px-2"
        defaultValue={String(connection?.capabilities.output_format ?? "prompt_json")}
      >
        <option value="prompt_json">Prompted JSON</option>
        <option value="json_object">JSON object</option>
        <option value="json_schema">JSON schema</option>
      </select>
      <Label htmlFor={`${id}-tokens`}>Gateway token limit field</Label>
      <select
        id={`${id}-tokens`}
        name="tokenLimitField"
        className="h-9 rounded-md border bg-background px-2"
        defaultValue={String(connection?.capabilities.token_limit_field ?? "max_tokens")}
      >
        <option value="max_tokens">max_tokens</option>
        <option value="max_completion_tokens">max_completion_tokens</option>
      </select>
      <div className="flex gap-2">
        <Button disabled={saving} type="submit">
          Save connection
        </Button>
        {connection && (
          <Button type="button" variant="ghost" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
      {problem && <p role="alert">{aiError(problem)}</p>}
    </form>
  );
}
