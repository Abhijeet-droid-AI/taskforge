"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowUpRight, FolderKanban, FolderPlus, Plus } from "lucide-react";

import { ProjectFormDialog } from "@/components/projects/project-form-dialog";
import { EmptyState, ErrorState } from "@/components/states";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useCurrentUser, useProjects } from "@/lib/queries";

export default function ProjectsPage() {
  const router = useRouter();
  const { data: user } = useCurrentUser();
  const { data: projects, isLoading, isError, error, refetch } = useProjects();
  const [createOpen, setCreateOpen] = useState(false);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Projects you own or belong to as a member.
          </p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <Plus />
          New project
        </Button>
      </div>

      {isLoading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((item) => (
            <Card key={item}>
              <CardHeader className="space-y-2">
                <Skeleton className="h-5 w-36" />
                <Skeleton className="h-4 w-full" />
                <Skeleton className="h-4 w-3/4" />
              </CardHeader>
              <CardFooter>
                <Skeleton className="h-3 w-28" />
              </CardFooter>
            </Card>
          ))}
        </div>
      ) : isError ? (
        <ErrorState
          title="Could not load projects"
          message={getErrorMessage(error)}
          onRetry={() => refetch()}
        />
      ) : projects && projects.length > 0 ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => (
            <Link
              key={project.id}
              href={`/projects/${project.id}`}
              className="group block h-full rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            >
              <Card className="flex h-full flex-col transition-all group-hover:border-primary/30 group-hover:shadow-sm">
                <CardHeader>
                  <div className="flex items-start justify-between gap-2">
                    <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-muted text-muted-foreground">
                      <FolderKanban className="size-4" />
                    </span>
                    <ArrowUpRight className="size-4 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />
                  </div>
                  <CardTitle className="text-base">
                    <span className="line-clamp-1">{project.name}</span>
                  </CardTitle>
                  <CardDescription className="line-clamp-2 min-h-10">
                    {project.description || "No description."}
                  </CardDescription>
                </CardHeader>
                <CardContent className="mt-auto">
                  <Badge variant="outline" className="text-[10px] uppercase">
                    {project.owner_id === user?.id ? "Owner" : "Member"}
                  </Badge>
                </CardContent>
                <CardFooter className="justify-between gap-2 text-xs text-muted-foreground">
                  <span className="truncate">Owner: {project.owner.name}</span>
                  <span className="shrink-0">{formatDate(project.created_at)}</span>
                </CardFooter>
              </Card>
            </Link>
          ))}
        </div>
      ) : (
        <EmptyState
          icon={FolderPlus}
          title="No projects yet"
          description="Create your first project. You will be its owner and can add team members."
          action={
            <Button onClick={() => setCreateOpen(true)}>
              <Plus />
              New project
            </Button>
          }
        />
      )}

      <ProjectFormDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        onSaved={(project) => router.push(`/projects/${project.id}`)}
      />
    </div>
  );
}
