"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";
import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  Clock3,
  Flag,
  FolderKanban,
  Loader2,
  Pencil,
  Trash2,
  UserRound,
  Users,
} from "lucide-react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { ErrorState, InlineAlert } from "@/components/states";
import { PriorityBadge, StatusBadge } from "@/components/tasks/task-badges";
import { TaskFormDialog } from "@/components/tasks/task-form-dialog";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage, isApiErrorStatus } from "@/lib/api";
import {
  STATUS_LABELS,
  formatDate,
  formatDateTime,
  getInitials,
  isOverdue,
} from "@/lib/format";
import {
  useCurrentUser,
  useDeleteTask,
  useProject,
  useProjectMembers,
  useTask,
  useTransitionTask,
} from "@/lib/queries";
import type { TaskStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const STATUS_ITEMS = [
  { label: "Todo", value: "todo" },
  { label: "In Progress", value: "in_progress" },
  { label: "Completed", value: "completed" },
];

function DetailItem({
  label,
  icon: Icon,
  children,
}: {
  label: string;
  icon: typeof Flag;
  children: React.ReactNode;
}) {
  return (
    <div className="space-y-1">
      <dt className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide text-muted-foreground">
        <Icon className="size-3.5" />
        {label}
      </dt>
      <dd className="text-sm">{children}</dd>
    </div>
  );
}

export default function TaskDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const taskId = params.id;

  const { data: task, isLoading, isError, error, refetch } = useTask(taskId);
  const projectId = task?.project_id;
  const { data: project } = useProject(projectId);
  const { data: me } = useCurrentUser();
  const { data: members = [] } = useProjectMembers(projectId);
  const transition = useTransitionTask();
  const deleteTask = useDeleteTask();

  const [editOpen, setEditOpen] = useState(false);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [statusError, setStatusError] = useState<string | null>(null);

  if (isLoading) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-4 w-36" />
        <div className="flex items-start justify-between gap-4">
          <div className="space-y-2">
            <Skeleton className="h-8 w-72" />
            <Skeleton className="h-5 w-24 rounded-full" />
          </div>
          <Skeleton className="h-8 w-24" />
        </div>
        <div className="grid gap-6 lg:grid-cols-3">
          <Skeleton className="h-64 rounded-xl lg:col-span-2" />
          <Skeleton className="h-64 rounded-xl" />
        </div>
      </div>
    );
  }

  if (isError || !task) {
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
          title={notFound ? "Task not found" : "Access denied"}
          message={
            notFound
              ? "This task does not exist or was deleted."
              : isApiErrorStatus(error, 403)
                ? "Only project members can view this task."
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

  const isOwner = Boolean(project && me && project.owner_id === me.id);
  const canEdit = Boolean(me && (me.id === task.creator_id || me.id === task.assignee_id));
  const canDelete = isOwner && task.status === "todo";
  const overdue = isOverdue(task.due_date, task.status);

  const handleStatusChange = async (next: TaskStatus) => {
    if (next === task.status || transition.isPending) return;
    setStatusError(null);
    try {
      await transition.mutateAsync({ taskId: task.id, status: next });
      toast.success(
        next === "completed"
          ? "Task completed."
          : `Task moved to ${STATUS_LABELS[next]}.`,
      );
    } catch (err) {
      setStatusError(getErrorMessage(err));
    }
  };

  const handleDelete = async () => {
    await deleteTask.mutateAsync({ taskId: task.id, projectId: task.project_id });
    toast.success("Task deleted.");
    router.push(`/projects/${task.project_id}`);
  };

  return (
    <div className="space-y-6">
      <Link
        href={`/projects/${task.project_id}`}
        className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeft className="size-4" />
        Back to {project?.name ?? "project"}
      </Link>

      <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0 space-y-2">
          <h1 className="break-words text-2xl font-semibold tracking-tight">{task.title}</h1>
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={task.status} />
            <PriorityBadge priority={task.priority} />
          </div>
        </div>
        <div className="flex shrink-0 gap-2">
          {canEdit ? (
            <Button variant="outline" onClick={() => setEditOpen(true)}>
              <Pencil />
              Edit
            </Button>
          ) : null}
          {canDelete ? (
            <Button variant="destructive" onClick={() => setDeleteOpen(true)}>
              <Trash2 />
              Delete
            </Button>
          ) : null}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <CardHeader>
              <CardTitle>Description</CardTitle>
            </CardHeader>
            <CardContent>
              <p
                className={cn(
                  "whitespace-pre-wrap text-sm leading-relaxed",
                  !task.description && "italic text-muted-foreground",
                )}
              >
                {task.description || "No description provided."}
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Details</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="grid gap-x-6 gap-y-5 sm:grid-cols-2">
                <DetailItem label="Assignee" icon={UserRound}>
                  {task.assignee ? (
                    <span className="inline-flex items-center gap-2">
                      <Avatar className="size-6">
                        <AvatarFallback className="text-[10px]">
                          {getInitials(task.assignee.name)}
                        </AvatarFallback>
                      </Avatar>
                      <span>
                        {task.assignee.name}
                        <span className="block text-xs text-muted-foreground">
                          {task.assignee.email}
                        </span>
                      </span>
                    </span>
                  ) : (
                    <span className="text-muted-foreground">Unassigned</span>
                  )}
                </DetailItem>

                <DetailItem label="Creator" icon={Users}>
                  <span className="inline-flex items-center gap-2">
                    <Avatar className="size-6">
                      <AvatarFallback className="text-[10px]">
                        {getInitials(task.creator.name)}
                      </AvatarFallback>
                    </Avatar>
                    <span>{task.creator.name}</span>
                  </span>
                </DetailItem>

                <DetailItem label="Priority" icon={Flag}>
                  <PriorityBadge priority={task.priority} />
                </DetailItem>

                <DetailItem label="Due date" icon={CalendarDays}>
                  <span className={cn(overdue && "font-medium text-destructive")}>
                    {task.due_date ? formatDate(task.due_date) : "Not set"}
                    {overdue ? " (overdue)" : ""}
                  </span>
                </DetailItem>

                <DetailItem label="Project" icon={FolderKanban}>
                  <Link
                    href={`/projects/${task.project_id}`}
                    className="font-medium underline-offset-4 hover:underline"
                  >
                    {project?.name ?? "Open project"}
                  </Link>
                </DetailItem>

                <DetailItem label="Completed at" icon={CheckCircle2}>
                  {task.completed_at ? (
                    formatDateTime(task.completed_at)
                  ) : (
                    <span className="text-muted-foreground">Not completed</span>
                  )}
                </DetailItem>

                <DetailItem label="Created" icon={Clock3}>
                  {formatDateTime(task.created_at)}
                </DetailItem>

                <DetailItem label="Last updated" icon={Clock3}>
                  {formatDateTime(task.updated_at)}
                </DetailItem>
              </dl>
            </CardContent>
          </Card>
        </div>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Status</CardTitle>
              <CardDescription>
                Move the task through its workflow. Changes are saved right away.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <Select
                items={STATUS_ITEMS}
                value={task.status}
                disabled={transition.isPending}
                onValueChange={(next) => {
                  if (next) void handleStatusChange(next as TaskStatus);
                }}
              >
                <SelectTrigger className="w-full" aria-label="Task status">
                  <SelectValue placeholder="Select status" />
                </SelectTrigger>
                <SelectContent>
                  {STATUS_ITEMS.map((item) => (
                    <SelectItem key={item.value} value={item.value}>
                      {item.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>

              {transition.isPending ? (
                <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <Loader2 className="size-3 animate-spin" />
                  Updating status...
                </p>
              ) : null}

              {statusError ? <InlineAlert message={statusError} /> : null}

              <div className="space-y-1.5 rounded-lg bg-muted/60 p-3 text-xs text-muted-foreground">
                <p>
                  <span className="font-medium text-foreground">Completion rule:</span> the task
                  needs an assignee, a description and a due date.
                </p>
                <p>
                  <span className="font-medium text-foreground">Allowed moves:</span> Todo ↔ In
                  Progress, and Todo or In Progress → Completed. Completed tasks can only be
                  reopened to Todo.
                </p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-sm">Permissions</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs text-muted-foreground">
              <p>Any project member can change the status.</p>
              <p>Only the task creator or assignee can edit the task.</p>
              <p>The project owner can delete the task while it is Todo.</p>
              {project ? (
                <Badge variant="outline" className="mt-1 text-[10px] uppercase">
                  {isOwner ? "You own this project" : "Project member"}
                </Badge>
              ) : null}
            </CardContent>
          </Card>
        </div>
      </div>

      {canEdit ? (
        <TaskFormDialog
          projectId={task.project_id}
          members={members}
          task={task}
          open={editOpen}
          onOpenChange={setEditOpen}
        />
      ) : null}

      {canDelete ? (
        <ConfirmDialog
          open={deleteOpen}
          onOpenChange={setDeleteOpen}
          title="Delete task"
          description={`Delete "${task.title}"? This action cannot be undone.`}
          confirmLabel="Delete task"
          onConfirm={handleDelete}
        />
      ) : null}
    </div>
  );
}
