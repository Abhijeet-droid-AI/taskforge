import { Badge } from "@/components/ui/badge";
import {
  PRIORITY_BADGE_STYLES,
  PRIORITY_LABELS,
  STATUS_BADGE_STYLES,
  STATUS_DOT_STYLES,
  STATUS_LABELS,
} from "@/lib/format";
import type { TaskPriority, TaskStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

export function StatusBadge({ status }: { status: TaskStatus }) {
  return (
    <Badge
      variant="outline"
      className={cn("gap-1.5 border font-medium", STATUS_BADGE_STYLES[status])}
    >
      <span className={cn("size-1.5 rounded-full", STATUS_DOT_STYLES[status])} />
      {STATUS_LABELS[status]}
    </Badge>
  );
}

export function PriorityBadge({ priority }: { priority: TaskPriority }) {
  return (
    <Badge
      variant="outline"
      className={cn("border font-medium", PRIORITY_BADGE_STYLES[priority])}
    >
      {PRIORITY_LABELS[priority]}
    </Badge>
  );
}
