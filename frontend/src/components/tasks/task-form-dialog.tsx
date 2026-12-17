"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { toast } from "sonner";

import { InlineAlert } from "@/components/states";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { getErrorMessage } from "@/lib/api";
import { PRIORITY_LABELS } from "@/lib/format";
import { useCreateTask, useUpdateTask } from "@/lib/queries";
import { taskFormSchema, type TaskFormInput } from "@/lib/schemas";
import type { Member, Task } from "@/lib/types";

const UNASSIGNED = "unassigned";

const PRIORITY_ITEMS = [
  { label: PRIORITY_LABELS.low, value: "low" },
  { label: PRIORITY_LABELS.medium, value: "medium" },
  { label: PRIORITY_LABELS.high, value: "high" },
];

const EMPTY_VALUES: TaskFormInput = {
  title: "",
  description: "",
  assignee_id: "",
  priority: "medium",
  due_date: "",
};

export function TaskFormDialog({
  projectId,
  members,
  task,
  open,
  onOpenChange,
}: {
  projectId: string;
  members: Member[];
  task?: Task;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const isEdit = Boolean(task);
  const createTask = useCreateTask(projectId);
  const updateTask = useUpdateTask();
  const [formError, setFormError] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    reset,
    control,
    formState: { errors, isSubmitting },
  } = useForm<TaskFormInput>({
    resolver: zodResolver(taskFormSchema),
    defaultValues: EMPTY_VALUES,
  });

  useEffect(() => {
    if (!open) return;
    reset(
      task
        ? {
            title: task.title,
            description: task.description,
            assignee_id: task.assignee_id ?? "",
            priority: task.priority,
            due_date: task.due_date ?? "",
          }
        : EMPTY_VALUES,
    );
    setFormError(null);
  }, [open, reset, task]);

  const assigneeItems = [
    { label: "Unassigned", value: UNASSIGNED },
    ...members.map((member) => ({
      label: `${member.user.name} (${member.user.email})`,
      value: member.user_id,
    })),
  ];

  const onSubmit = async (values: TaskFormInput) => {
    setFormError(null);
    const payload = {
      title: values.title,
      description: values.description,
      assignee_id: values.assignee_id || null,
      priority: values.priority,
      due_date: values.due_date || null,
    };
    try {
      if (task) {
        await updateTask.mutateAsync({ taskId: task.id, data: payload });
        toast.success("Task updated.");
      } else {
        await createTask.mutateAsync(payload);
        toast.success("Task created.");
      }
      onOpenChange(false);
    } catch (error) {
      setFormError(getErrorMessage(error));
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!isSubmitting) onOpenChange(next);
      }}
    >
      <DialogContent className="max-h-[90svh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{isEdit ? "Edit task" : "New task"}</DialogTitle>
          <DialogDescription>
            {isEdit
              ? "Update the task details. Use the status control on the task page to change progress."
              : "Add a task to this project. You can assign it to any project member."}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
          {formError ? <InlineAlert message={formError} /> : null}

          <div className="space-y-1.5">
            <Label htmlFor="task-title">Title</Label>
            <Input
              id="task-title"
              placeholder="Design the landing page"
              aria-invalid={Boolean(errors.title)}
              {...register("title")}
            />
            {errors.title ? (
              <p className="text-sm text-destructive">{errors.title.message}</p>
            ) : null}
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="task-description">Description</Label>
            <Textarea
              id="task-description"
              rows={4}
              placeholder="Add details, acceptance criteria, or links."
              aria-invalid={Boolean(errors.description)}
              {...register("description")}
            />
            {errors.description ? (
              <p className="text-sm text-destructive">{errors.description.message}</p>
            ) : null}
          </div>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="task-assignee">Assignee</Label>
              <Controller
                control={control}
                name="assignee_id"
                render={({ field }) => (
                  <Select
                    items={assigneeItems}
                    value={field.value || UNASSIGNED}
                    onValueChange={(next) => {
                      field.onChange(next === UNASSIGNED || next === null ? "" : next);
                    }}
                  >
                    <SelectTrigger id="task-assignee" className="w-full">
                      <SelectValue placeholder="Unassigned" />
                    </SelectTrigger>
                    <SelectContent>
                      {assigneeItems.map((item) => (
                        <SelectItem key={item.value} value={item.value}>
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="task-priority">Priority</Label>
              <Controller
                control={control}
                name="priority"
                render={({ field }) => (
                  <Select
                    items={PRIORITY_ITEMS}
                    value={field.value}
                    onValueChange={(next) => {
                      if (next) field.onChange(next);
                    }}
                  >
                    <SelectTrigger id="task-priority" className="w-full">
                      <SelectValue placeholder="Priority" />
                    </SelectTrigger>
                    <SelectContent>
                      {PRIORITY_ITEMS.map((item) => (
                        <SelectItem key={item.value} value={item.value}>
                          {item.label}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                )}
              />
            </div>
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="task-due-date">Due date</Label>
            <Input
              id="task-due-date"
              type="date"
              aria-invalid={Boolean(errors.due_date)}
              {...register("due_date")}
            />
            {errors.due_date ? (
              <p className="text-sm text-destructive">{errors.due_date.message}</p>
            ) : null}
            <p className="text-xs text-muted-foreground">
              A task needs an assignee, a description and a due date before it can be completed.
            </p>
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={isSubmitting}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={isSubmitting}>
              {isSubmitting ? (
                <>
                  <Loader2 className="animate-spin" />
                  Saving...
                </>
              ) : isEdit ? (
                "Save changes"
              ) : (
                "Create task"
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
