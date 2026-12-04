import { createProject } from "@repo/api-client";
import { projectCreateSchema } from "@repo/contracts/projects";
import { Button } from "@repo/ui/components/button";
import { Input } from "@repo/ui/components/input";
import { Label } from "@repo/ui/components/label";
import { useForm } from "@tanstack/react-form";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { apiClient } from "../api";
import { projectsQuery } from "../features/projects/queries";

export const Route = createFileRoute("/_projects/projects/new")({ component: NewProject });

function NewProject() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const mutation = useMutation({
    mutationFn: (title: string) => createProject(apiClient, title),
    onSuccess: async ({ id }) => {
      await queryClient.invalidateQueries({ queryKey: projectsQuery.queryKey });
      await navigate({ to: "/projects/$projectId", params: { projectId: id } });
    },
  });
  const form = useForm({
    defaultValues: { title: "" },
    onSubmit: ({ value }) => mutation.mutate(projectCreateSchema.parse(value).title),
  });

  return (
    <section className="grid max-w-xl gap-6">
      <Link className="text-sm underline" to="/projects">
        Projects
      </Link>
      <h1 className="text-3xl font-semibold">New project</h1>
      <form
        className="grid gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          void form.handleSubmit();
        }}
      >
        <form.Field name="title">
          {(field) => (
            <div className="grid gap-2">
              <Label htmlFor="project-title">Project title</Label>
              <Input
                id="project-title"
                autoFocus
                required
                maxLength={120}
                value={field.state.value}
                onChange={(event) => field.handleChange(event.target.value)}
              />
            </div>
          )}
        </form.Field>
        {mutation.error ? <p role="alert">{mutation.error.message}</p> : null}
        <form.Subscribe selector={(state) => state.values.title.trim()}>
          {(title) => (
            <Button
              type="submit"
              className="justify-self-start"
              disabled={mutation.isPending || !title}
            >
              Create project
            </Button>
          )}
        </form.Subscribe>
      </form>
    </section>
  );
}
