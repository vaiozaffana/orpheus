import { Button } from "@repo/ui/components/button";
import { useSuspenseQuery } from "@tanstack/react-query";
import { createFileRoute, Link } from "@tanstack/react-router";
import { projectsQuery } from "../features/projects/queries";

export const Route = createFileRoute("/_projects/projects/")({
  loader: ({ context }) => context.queryClient.ensureQueryData(projectsQuery),
  component: Projects,
});

function Projects() {
  const { data: projects } = useSuspenseQuery(projectsQuery);
  return (
    <section className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl font-semibold">Projects</h1>
        <Button asChild>
          <Link to="/projects/new">New project</Link>
        </Button>
      </div>
      {projects.length === 0 ? (
        <p className="text-muted-foreground">
          Create a project to start writing your video script.
        </p>
      ) : null}
      <ul className="divide-y rounded-lg border">
        {projects.map((project) => (
          <li key={project.id} className="flex flex-wrap items-center justify-between gap-4 p-4">
            <Link
              className="font-medium underline-offset-4 hover:underline"
              to="/projects/$projectId"
              params={{ projectId: project.id }}
            >
              {project.title}
            </Link>
            <span className="text-sm text-muted-foreground">
              {project.durationSeconds}s · {project.language.toUpperCase()}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
