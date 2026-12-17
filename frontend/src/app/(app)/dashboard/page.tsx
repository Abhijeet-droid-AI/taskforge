"use client";

import Link from "next/link";
import {
  Activity,
  ArrowRight,
  CheckCircle2,
  Clock3,
  FolderKanban,
  FolderPlus,
  ListTodo,
} from "lucide-react";

import { EmptyState, ErrorState, InlineAlert } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useCurrentUser, useDashboard, useProjects } from "@/lib/queries";
import { cn } from "@/lib/utils";

const STAT_DEFINITIONS = [
  {
    key: "total_projects",
    label: "Total Projects",
    icon: FolderKanban,
    className: "bg-slate-100 text-slate-700",
  },
  {
    key: "active_projects",
    label: "Active Projects",
    icon: Activity,
    className: "bg-blue-50 text-blue-700",
  },
  {
    key: "total_tasks",
    label: "Total Tasks",
    icon: ListTodo,
    className: "bg-violet-50 text-violet-700",
  },
  {
    key: "completed_tasks",
    label: "Completed Tasks",
    icon: CheckCircle2,
    className: "bg-emerald-50 text-emerald-700",
  },
  {
    key: "pending_tasks",
    label: "Pending Tasks",
    icon: Clock3,
    className: "bg-amber-50 text-amber-700",
  },
] as const;

export default function DashboardPage() {
  const { data: user } = useCurrentUser();
  const { data: stats, isLoading, isError, error, refetch } = useDashboard();
  const {
    data: projects,
    isLoading: projectsLoading,
    isError: projectsError,
    error: projectsErrorValue,
    refetch: refetchProjects,
  } = useProjects();

  const firstName = user?.name.split(" ")[0];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          {firstName ? `Welcome back, ${firstName}` : "Dashboard"}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          A quick look at your projects and tasks.
        </p>
      </div>

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {STAT_DEFINITIONS.map((stat) => (
            <Card key={stat.key}>
              <CardHeader>
                <Skeleton className="h-4 w-24" />
              </CardHeader>
              <CardContent className="space-y-2">
                <Skeleton className="h-8 w-12" />
              </CardContent>
            </Card>
          ))}
        </div>
      ) : isError ? (
        <ErrorState
          title="Could not load dashboard"
          message={getErrorMessage(error)}
          onRetry={() => refetch()}
        />
      ) : stats ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {STAT_DEFINITIONS.map((stat) => {
            const Icon = stat.icon;
            return (
              <Card key={stat.key}>
                <CardHeader>
                  <CardDescription className="flex items-center gap-2 text-xs font-medium uppercase tracking-wide">
                    <span className={cn("flex size-7 items-center justify-center rounded-md", stat.className)}>
                      <Icon className="size-4" />
                    </span>
                    {stat.label}
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  <p className="text-3xl font-semibold tracking-tight">{stats[stat.key]}</p>
                </CardContent>
              </Card>
            );
          })}
        </div>
      ) : null}

      <Card>
        <CardHeader>
          <CardTitle>Your projects</CardTitle>
          <CardDescription>The projects you own or belong to.</CardDescription>
          <CardAction>
            <Link href="/projects" className={buttonVariants({ variant: "outline", size: "sm" })}>
              View all
              <ArrowRight />
            </Link>
          </CardAction>
        </CardHeader>
        <CardContent>
          {projectsLoading ? (
            <div className="space-y-3">
              {[0, 1, 2].map((item) => (
                <div key={item} className="flex items-center justify-between gap-4">
                  <div className="flex-1 space-y-1.5">
                    <Skeleton className="h-4 w-40" />
                    <Skeleton className="h-3 w-64" />
                  </div>
                  <Skeleton className="h-8 w-20" />
                </div>
              ))}
            </div>
          ) : projectsError ? (
            <InlineAlert message={getErrorMessage(projectsErrorValue)} />
          ) : projects && projects.length > 0 ? (
            <ul className="divide-y">
              {projects.slice(0, 5).map((project) => (
                <li
                  key={project.id}
                  className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <Link
                        href={`/projects/${project.id}`}
                        className="truncate font-medium underline-offset-4 hover:underline"
                      >
                        {project.name}
                      </Link>
                      {project.owner_id === user?.id ? (
                        <Badge variant="secondary" className="text-[10px] uppercase">
                          Owner
                        </Badge>
                      ) : null}
                    </div>
                    <p className="mt-0.5 line-clamp-1 text-sm text-muted-foreground">
                      {project.description || "No description."}
                    </p>
                  </div>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    Created {formatDate(project.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState
              className="border-0 py-6"
              icon={FolderPlus}
              title="No projects yet"
              description="Create your first project to start organizing tasks."
              action={
                <Link href="/projects" className={buttonVariants({ size: "sm" })}>
                  Go to projects
                </Link>
              }
            />
          )}
          {projectsError ? (
            <div className="mt-3">
              <Button variant="outline" size="sm" onClick={() => refetchProjects()}>
                Try again
              </Button>
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
