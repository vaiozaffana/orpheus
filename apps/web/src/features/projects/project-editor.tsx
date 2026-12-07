import {
  assetDownloadUrl,
  deleteProject,
  saveProjectScript,
  updateProject,
} from "@repo/api-client";
import {
  projectSettingsSchema,
  scriptCreateSchema,
  type ProjectDetail,
} from "@repo/contracts/projects";
import type { ScriptDraft } from "@repo/contracts/discovery";
import { Button } from "@repo/ui/components/button";
import { Input } from "@repo/ui/components/input";
import { Label } from "@repo/ui/components/label";
import { Textarea } from "@repo/ui/components/textarea";
import { useForm } from "@tanstack/react-form";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { apiClient } from "../../api";
import { Discover, DraftSources, ScriptGenerator } from "./discovery";
import { projectQuery, projectsQuery } from "./queries";
import { RunPanel } from "./run-panel";

const templates = {
  kinetic_typography: "Kinetic typography",
  fact_cards: "Fact cards",
  animated_diagrams: "Animated diagrams",
} as const;
const selectStyle = "h-9 rounded-md border bg-background px-2 text-sm";
export const steps = ["discover", "script", "settings", "review"] as const;
type Step = (typeof steps)[number];

export function ProjectEditor({ project, step }: { project: ProjectDetail; step: Step }) {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const go = (next: Step) => {
    void navigate({
      to: "/projects/$projectId",
      params: { projectId: project.id },
      search: { step: next },
    });
  };
  const remove = useMutation({
    mutationFn: () => deleteProject(apiClient, project.id),
    onSuccess: async () => {
      await navigate({ to: "/projects" });
      queryClient.removeQueries({ queryKey: projectQuery(project.id).queryKey });
      await queryClient.invalidateQueries({ queryKey: projectsQuery.queryKey });
    },
  });

  return (
    <div className="grid max-w-4xl gap-8">
      <header className="grid gap-3">
        <Link className="text-sm underline" to="/projects">
          Projects
        </Link>
        <h1 className="break-words text-3xl font-semibold">{project.title}</h1>
      </header>
      <nav
        aria-label="Creator steps"
        className="flex flex-wrap gap-x-5 gap-y-2 border-b pb-3 text-sm"
      >
        {steps.map((value) => (
          <Link
            key={value}
            className={`capitalize ${step === value ? "font-semibold underline" : "text-muted-foreground"}`}
            to="/projects/$projectId"
            params={{ projectId: project.id }}
            search={{ step: value }}
            aria-current={step === value ? "step" : undefined}
          >
            {value}
          </Link>
        ))}
      </nav>
      {step === "discover" ? <Discover project={project} onSelect={() => go("script")} /> : null}
      {step === "script" ? (
        <ScriptStep
          key={project.script?.id ?? "empty"}
          project={project}
          onNext={() => go("settings")}
        />
      ) : null}
      {step === "settings" ? <SettingsForm project={project} onNext={() => go("review")} /> : null}
      {step === "review" ? (
        <>
          <section className="grid gap-3 rounded-lg border p-5" aria-labelledby="review-heading">
            <h2 id="review-heading" className="text-lg font-semibold">
              Review video
            </h2>
            <p className="text-sm">
              {templates[project.template]} · {project.language === "id" ? "Indonesian" : "English"}{" "}
              · {project.durationSeconds}s
            </p>
            {project.script ? (
              <>
                <p className="text-sm font-medium">Script revision {project.script.revision}</p>
                <p className="whitespace-pre-wrap break-words text-sm">{project.script.content}</p>
                {project.script.provenance ? (
                  <>
                    <p className="text-sm text-muted-foreground">
                      {project.script.provenance.draft.mode === "fixture"
                        ? "Offline draft"
                        : "Live draft"}
                      {project.script.provenance.edited
                        ? " · edited, with sources from the original draft"
                        : ""}
                    </p>
                    <DraftSources draft={project.script.provenance.draft} />
                  </>
                ) : null}
              </>
            ) : (
              <p className="text-sm">Save a script revision before preparing the video.</p>
            )}
          </section>
          <RunPanel
            key={project.updatedAt + (project.script?.id ?? "")}
            projectId={project.id}
            scriptRevisionId={project.script?.id}
            language={project.language}
            duration={project.durationSeconds}
          />
          <section className="grid gap-3 rounded-lg border p-5" aria-labelledby="renders-heading">
            <div className="flex items-center justify-between gap-3">
              <h2 id="renders-heading" className="text-lg font-semibold">
                Rendered videos
              </h2>
              <Button
                type="button"
                variant="outline"
                onClick={() => {
                  void queryClient.invalidateQueries({
                    queryKey: projectQuery(project.id).queryKey,
                  });
                }}
              >
                Refresh
              </Button>
            </div>
            {project.assets.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Local renders appear here after they finish.
              </p>
            ) : null}
            {project.assets.map((asset) => (
              <a
                key={asset.id}
                className="text-sm underline"
                href={assetDownloadUrl(apiClient, asset.id)}
              >
                Download {asset.durationFrames / 30}s MP4 ·{" "}
                {new Date(asset.createdAt).toLocaleString()}
              </a>
            ))}
          </section>
          <div className="grid justify-items-start gap-2">
            <Button
              type="button"
              variant="destructive"
              disabled={remove.isPending}
              onClick={() => {
                if (window.confirm("Delete this project and remove access to its videos?"))
                  remove.mutate();
              }}
            >
              Delete project
            </Button>
            {remove.error ? <p role="alert">{remove.error.message}</p> : null}
          </div>
        </>
      ) : null}
    </div>
  );
}

function SettingsForm({ project, onNext }: { project: ProjectDetail; onNext: () => void }) {
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (values: {
      title: string;
      template: string;
      language: string;
      durationSeconds: number;
    }) => updateProject(apiClient, project.id, projectSettingsSchema.parse(values)),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: projectsQuery.queryKey });
      onNext();
    },
  });
  const form = useForm({
    defaultValues: {
      title: project.title,
      template: project.template as string,
      language: project.language as string,
      durationSeconds: project.durationSeconds as number,
    },
    onSubmit: ({ value }) => save.mutate(value),
  });

  return (
    <form
      className="grid gap-4 rounded-lg border p-5"
      onSubmit={(event) => {
        event.preventDefault();
        void form.handleSubmit();
      }}
    >
      <h2 className="text-lg font-semibold">Creative settings</h2>
      <form.Field name="title">
        {(field) => (
          <div className="grid gap-2">
            <Label htmlFor="edit-project-title">Project title</Label>
            <Input
              id="edit-project-title"
              required
              maxLength={120}
              value={field.state.value}
              onChange={(event) => field.handleChange(event.target.value)}
            />
          </div>
        )}
      </form.Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <form.Field name="template">
          {(field) => (
            <label className="grid gap-2 text-sm font-medium">
              Template
              <select
                className={selectStyle}
                value={field.state.value}
                onChange={(event) => field.handleChange(event.target.value)}
              >
                {Object.entries(templates).map(([id, label]) => (
                  <option key={id} value={id}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          )}
        </form.Field>
        <form.Field name="language">
          {(field) => (
            <label className="grid gap-2 text-sm font-medium">
              Language
              <select
                className={selectStyle}
                value={field.state.value}
                onChange={(event) => field.handleChange(event.target.value)}
              >
                <option value="en">English</option>
                <option value="id">Indonesia</option>
              </select>
            </label>
          )}
        </form.Field>
        <form.Field name="durationSeconds">
          {(field) => (
            <label className="grid gap-2 text-sm font-medium">
              Duration
              <select
                className={selectStyle}
                value={field.state.value}
                onChange={(event) => field.handleChange(Number(event.target.value))}
              >
                <option value={30}>30 seconds</option>
                <option value={60}>60 seconds</option>
              </select>
            </label>
          )}
        </form.Field>
      </div>
      {save.error ? <p role="alert">{save.error.message}</p> : null}
      <form.Subscribe selector={(state) => state.values.title.trim()}>
        {(title) => (
          <Button type="submit" className="justify-self-start" disabled={save.isPending || !title}>
            Save settings
          </Button>
        )}
      </form.Subscribe>
    </form>
  );
}

function ScriptStep({ project, onNext }: { project: ProjectDetail; onNext: () => void }) {
  const [loaded, setLoaded] = useState<{ draft: ScriptDraft; id: string }>();
  return (
    <>
      <ScriptGenerator project={project} onDraft={(draft, id) => setLoaded({ draft, id })} />
      <ScriptForm key={loaded?.id ?? "manual"} project={project} loaded={loaded} onNext={onNext} />
    </>
  );
}

function ScriptForm({
  project,
  loaded,
  onNext,
}: {
  project: ProjectDetail;
  loaded?: { draft: ScriptDraft; id: string };
  onNext: () => void;
}) {
  const queryClient = useQueryClient();
  const [keepSources, setKeepSources] = useState(true);
  const generationId = keepSources
    ? (loaded?.id ?? project.script?.provenance?.generationOperationId)
    : undefined;
  const save = useMutation({
    mutationFn: (content: string) =>
      saveProjectScript(apiClient, project.id, content, generationId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: projectQuery(project.id).queryKey });
      onNext();
    },
  });
  const form = useForm({
    defaultValues: {
      content: loaded
        ? [loaded.draft.hook, ...loaded.draft.segments.map((part) => part.text)].join("\n\n")
        : (project.script?.content ?? ""),
    },
    onSubmit: ({ value }) => save.mutate(scriptCreateSchema.parse(value).content),
  });

  return (
    <form
      className="grid gap-4 rounded-lg border p-5"
      onSubmit={(event) => {
        event.preventDefault();
        void form.handleSubmit();
      }}
    >
      <h2 className="text-lg font-semibold">Script editor</h2>
      {project.script ? (
        <p className="text-sm text-muted-foreground">Revision {project.script.revision}</p>
      ) : null}
      <form.Field name="content">
        {(field) => (
          <div className="grid gap-2">
            <Label htmlFor="project-script">Script</Label>
            <Textarea
              id="project-script"
              rows={8}
              required
              maxLength={6000}
              value={field.state.value}
              onChange={(event) => field.handleChange(event.target.value)}
            />
          </div>
        )}
      </form.Field>
      {loaded || project.script?.provenance ? (
        <label className="flex gap-2 text-sm">
          <input
            type="checkbox"
            checked={keepSources}
            onChange={(event) => setKeepSources(event.target.checked)}
          />
          Keep original draft and its sources with this revision
        </label>
      ) : null}
      {save.error ? <p role="alert">{save.error.message}</p> : null}
      <form.Subscribe selector={(state) => state.values.content.trim()}>
        {(content) => (
          <Button
            type="submit"
            className="justify-self-start"
            disabled={
              save.isPending ||
              !content ||
              (project.script?.content === content &&
                project.script?.provenance?.generationOperationId === generationId)
            }
          >
            Save script revision
          </Button>
        )}
      </form.Subscribe>
    </form>
  );
}
