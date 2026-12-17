"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Plus,
  RotateCcw,
  Search,
  SearchX,
  UserRound,
} from "lucide-react";

import { EmptyState, InlineAlert } from "@/components/states";
import { PriorityBadge, StatusBadge } from "@/components/tasks/task-badges";
import { TaskFormDialog } from "@/components/tasks/task-form-dialog";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { getErrorMessage } from "@/lib/api";
import { formatDate, getInitials, isOverdue } from "@/lib/format";
import { useTasks, type TaskFilters } from "@/lib/queries";
import type { Member, TaskPriority, TaskStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 8;

type StatusFilter = "all" | TaskStatus;
type PriorityFilter = "all" | TaskPriority;

const STATUS_FILTER_ITEMS = [
  { label: "All statuses", value: "all" },
  { label: "Todo", value: "todo" },
  { label: "In Progress", value: "in_progress" },
  { label: "Completed", value: "completed" },
];

const PRIORITY_FILTER_ITEMS = [
  { label: "All priorities", value: "all" },
  { label: "Low", value: "low" },
  { label: "Medium", value: "medium" },
  { label: "High", value: "high" },
];

export function ProjectTasks({
  projectId,
  members,
}: {
  projectId: string;
  members: Member[];
}) {
  const [page, setPage] = useState(1);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<StatusFilter>("all");
  const [priority, setPriority] = useState<PriorityFilter>("all");
  const [createOpen, setCreateOpen] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const filters: TaskFilters = {
    search: search || undefined,
    status: status === "all" ? undefined : status,
    priority: priority === "all" ? undefined : priority,
    page,
    page_size: PAGE_SIZE,
  };
  const { data, isLoading, isError, error, refetch, isFetching } = useTasks(projectId, filters);

  const hasActiveFilters = searchInput.trim() !== "" || status !== "all" || priority !== "all";

  const clearFilters = () => {
    setSearchInput("");
    setSearch("");
    setStatus("all");
    setPriority("all");
    setPage(1);
  };

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const pages = data?.pages ?? 0;
  const start = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const end = start === 0 ? 0 : start + items.length - 1;

  return (
    <section className="space-y-4" aria-labelledby="project-tasks-heading">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex items-center gap-2">
          <h2 id="project-tasks-heading" className="text-lg font-semibold tracking-tight">
            Tasks
          </h2>
          {data ? (
            <Badge variant="secondary" className="mt-0.5">
              {total}
            </Badge>
          ) : null}
        </div>
        <Button onClick={() => setCreateOpen(true)}>
          <Plus />
          New task
        </Button>
      </div>

      <div className="flex flex-col gap-3 rounded-xl border bg-card p-3 sm:flex-row sm:flex-wrap sm:items-center">
        <div className="relative min-w-0 flex-1 sm:min-w-52">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
          <input
            type="search"
            value={searchInput}
            onChange={(event) => setSearchInput(event.target.value)}
            placeholder="Search by title or description..."
            aria-label="Search tasks"
            className="h-8 w-full rounded-lg border border-input bg-transparent pr-2.5 pl-8 text-sm outline-none transition-colors placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            items={STATUS_FILTER_ITEMS}
            value={status}
            onValueChange={(next) => {
              if (!next) return;
              setStatus(next as StatusFilter);
              setPage(1);
            }}
          >
            <SelectTrigger className="w-36" aria-label="Filter by status">
              <SelectValue placeholder="Status" />
            </SelectTrigger>
            <SelectContent>
              {STATUS_FILTER_ITEMS.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select
            items={PRIORITY_FILTER_ITEMS}
            value={priority}
            onValueChange={(next) => {
              if (!next) return;
              setPriority(next as PriorityFilter);
              setPage(1);
            }}
          >
            <SelectTrigger className="w-36" aria-label="Filter by priority">
              <SelectValue placeholder="Priority" />
            </SelectTrigger>
            <SelectContent>
              {PRIORITY_FILTER_ITEMS.map((item) => (
                <SelectItem key={item.value} value={item.value}>
                  {item.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>

          {hasActiveFilters ? (
            <Button variant="ghost" size="sm" onClick={clearFilters}>
              <RotateCcw />
              Clear
            </Button>
          ) : null}
        </div>
      </div>

      {isLoading ? (
        <div className="space-y-3">
          {[0, 1, 2, 3].map((item) => (
            <div key={item} className="rounded-xl border bg-card p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 space-y-2">
                  <Skeleton className="h-4 w-48" />
                  <Skeleton className="h-3 w-full max-w-md" />
                </div>
                <Skeleton className="h-5 w-16 rounded-full" />
              </div>
              <div className="mt-4 flex gap-3">
                <Skeleton className="h-5 w-20 rounded-full" />
                <Skeleton className="h-5 w-24 rounded-full" />
                <Skeleton className="h-5 w-28 rounded-full" />
              </div>
            </div>
          ))}
        </div>
      ) : isError ? (
        <InlineAlert message={getErrorMessage(error)} />
      ) : items.length === 0 ? (
        hasActiveFilters ? (
          <EmptyState
            icon={SearchX}
            title="No tasks match your filters"
            description="Try a different search text, or clear the filters to see all tasks."
            action={
              <Button variant="outline" size="sm" onClick={clearFilters}>
                Clear filters
              </Button>
            }
          />
        ) : (
          <EmptyState
            icon={ClipboardList}
            title="No tasks yet"
            description="Create the first task for this project and assign it to a team member."
            action={
              <Button size="sm" onClick={() => setCreateOpen(true)}>
                <Plus />
                New task
              </Button>
            }
          />
        )
      ) : (
        <>
          <ul className={cn("space-y-3 transition-opacity", isFetching && "opacity-60")}>
            {items.map((task) => {
              const overdue = isOverdue(task.due_date, task.status);
              return (
                <li key={task.id}>
                  <Link
                    href={`/tasks/${task.id}`}
                    className="block rounded-xl border bg-card p-4 outline-none transition-all hover:border-primary/30 hover:shadow-sm focus-visible:ring-3 focus-visible:ring-ring/50"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <h3 className="truncate font-medium">{task.title}</h3>
                        <p
                          className={cn(
                            "mt-1 line-clamp-2 text-sm text-muted-foreground",
                            !task.description && "italic",
                          )}
                        >
                          {task.description || "No description."}
                        </p>
                      </div>
                      <ChevronRight className="mt-1 size-4 shrink-0 text-muted-foreground" />
                    </div>
                    <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground">
                      <StatusBadge status={task.status} />
                      <PriorityBadge priority={task.priority} />
                      <span className="inline-flex items-center gap-1.5">
                        {task.assignee ? (
                          <>
                            <Avatar className="size-5">
                              <AvatarFallback className="text-[10px]">
                                {getInitials(task.assignee.name)}
                              </AvatarFallback>
                            </Avatar>
                            {task.assignee.name}
                          </>
                        ) : (
                          <>
                            <UserRound className="size-3.5" />
                            Unassigned
                          </>
                        )}
                      </span>
                      <span
                        className={cn(
                          "inline-flex items-center gap-1.5",
                          overdue && "font-medium text-destructive",
                        )}
                      >
                        <CalendarDays className="size-3.5" />
                        {task.due_date ? `Due ${formatDate(task.due_date)}` : "No due date"}
                      </span>
                    </div>
                  </Link>
                </li>
              );
            })}
          </ul>

          <div className="flex flex-col gap-2 text-sm text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
            <p>
              Showing {start}–{end} of {total} {total === 1 ? "task" : "tasks"}
            </p>
            {pages > 1 ? (
              <div className="flex items-center gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((current) => Math.max(1, current - 1))}
                  disabled={page <= 1 || isFetching}
                >
                  <ChevronLeft />
                  Previous
                </Button>
                <span className="px-1 tabular-nums">
                  Page {page} of {pages}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((current) => Math.min(pages, current + 1))}
                  disabled={page >= pages || isFetching}
                >
                  Next
                  <ChevronRight />
                </Button>
              </div>
            ) : null}
          </div>
        </>
      )}

      {isError ? (
        <Button variant="outline" size="sm" onClick={() => refetch()}>
          Try again
        </Button>
      ) : null}

      <TaskFormDialog
        projectId={projectId}
        members={members}
        open={createOpen}
        onOpenChange={setCreateOpen}
      />
    </section>
  );
}
