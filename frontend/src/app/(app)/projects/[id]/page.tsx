"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowLeft, Pencil, Trash2 } from "lucide-react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { MembersCard } from "@/components/projects/members-card";
import { ProjectFormDialog } from "@/components/projects/project-form-dialog";
import { ErrorState } from "@/components/states";
import { ProjectTasks } from "@/components/tasks/project-tasks";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage, isApiErrorStatus } from "@/lib/api";
import { formatDate, getInitials } from "@/lib/format";
import {
  useCurrentUser,
  useDeleteProject,
  useProject,
  useProjectMembers,
} from "@/lib/queries";

export default function ProjectDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const projectId = params.id;
  const { data: user } = useCurrentUser();
  const { data: project, isLoading, isError, error, refetch } = useProject(projectId);
  const { data: members } = useProjectMembers(project?.id);
  const deleteProject = useDeleteProject();
  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-4 w-32" />
        <div className="space-y-3">
          <Skeleton className="h-8 w-64" />
          <Skeleton className="h-4 w-full max-w-xl" />
          <Skeleton className="h-4 w-48" />
        </div>
        <div className="space-y-3">
          <Skeleton className="h-14 w-full rounded-xl" />
          <Skeleton className="h-24 w-full rounded-xl" />
          <Skeleton className="h-24 w-full rounded-xl" />
        </div>
      </div>
    );
  }

  if (isError || !project) {
    const notFound = isApiErrorStatus(error, 404);
    return (
      <div className="mx-auto max-w-xl space-y-4 py-6">
        <Link
          href="/projects"
          className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
        >
          <ArrowLeft className="size-4" />
          Back to projects
        </Link>
        <ErrorState
          title={notFound ? "Project not found" : "Access denied"}
          message={
            notFound
              ? "This project does not exist or was deleted."
              : isApiErrorStatus(error, 403)
                ? "Only project members can view this project."
                : getErrorMessage(error)
          }
        />
        <div className="flex justify-center gap-2">
          {!notFound && !isApiErrorStatus(error, 403) ? (
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              Try again
            </Button>
          ) : null}
          <Link href="/projects" className={buttonVariants({ variant: "outline", size: "sm" })}>
            View your projects
          </Link>
        </div>
      </div>
    );
  }

  const isOwner = user?.id === project.owner_id;

  const handleDelete = async () => {
    await deleteProject.mutateAsync(project.id);
    toast.success("Project deleted.");
    router.push("/projects");
  };

  return (
    <div className="space-y-6">
      <Link
        href="/projects"
        className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        Back to projects
      </Link>

      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="break-words text-2xl font-semibold tracking-tight">
              {project.name}
            </h1>
            <Badge variant="outline" className="text-[10px] uppercase">
              {isOwner ? "Owner" : "Member"}
            </Badge>
          </div>
          <p className="max-w-3xl whitespace-pre-line text-sm text-muted-foreground">
            {project.description || "No description."}
          </p>
          <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
            <Avatar className="size-5">
              <AvatarFallback className="text-[10px]">
                {getInitials(project.owner.name)}
              </AvatarFallback>
            </Avatar>
            <span>Owned by {project.owner.name}</span>
            <span aria-hidden>·</span>
            <span>Created {formatDate(project.created_at)}</span>
          </div>
        </div>

        {isOwner ? (
          <div className="flex shrink-0 gap-2">
            <Button variant="outline" onClick={() => setEditOpen(true)}>
              <Pencil />
              Edit
            </Button>
            <Button variant="destructive" onClick={() => setDeleteOpen(true)}>
              <Trash2 />
              Delete
            </Button>
          </div>
        ) : null}
      </div>

      <ProjectTasks projectId={project.id} members={members ?? []} />
      <MembersCard project={project} isOwner={isOwner} />

      {isOwner ? (
        <ProjectFormDialog open={editOpen} onOpenChange={setEditOpen} project={project} />
      ) : null}

      <ConfirmDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title="Delete project"
        description={`Delete "${project.name}"? All members, tasks, and task history in this project will be removed. This action cannot be undone.`}
        confirmLabel="Delete project"
        onConfirm={handleDelete}
      />
    </div>
  );
}
