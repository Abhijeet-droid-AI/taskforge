"use client";

import { Trash2, UserPlus, Users } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";

import { ConfirmDialog } from "@/components/confirm-dialog";
import { InlineAlert } from "@/components/states";
import { AddMemberDialog } from "@/components/projects/add-member-dialog";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { formatDate, getInitials } from "@/lib/format";
import { useProjectMembers, useRemoveMember } from "@/lib/queries";
import type { Member, Project } from "@/lib/types";

export function MembersCard({ project, isOwner }: { project: Project; isOwner: boolean }) {
  const { data: members, isLoading, isError, error, refetch } = useProjectMembers(project.id);
  const removeMember = useRemoveMember(project.id);
  const [addOpen, setAddOpen] = useState(false);
  const [removeTarget, setRemoveTarget] = useState<Member | null>(null);

  const handleRemove = async () => {
    if (!removeTarget) return;
    try {
      await removeMember.mutateAsync(removeTarget.user_id);
      toast.success(`${removeTarget.user.name} was removed from the project.`);
      setRemoveTarget(null);
    } catch (err) {
      // Rethrow so ConfirmDialog shows the API message (for example a 409 conflict).
      throw err;
    }
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Users className="size-4 text-muted-foreground" />
          Members
          {members ? (
            <Badge variant="secondary" className="ml-1">
              {members.length}
            </Badge>
          ) : null}
        </CardTitle>
        <CardDescription>People who can view and work on this project.</CardDescription>
        {isOwner ? (
          <CardAction>
            <Button size="sm" variant="outline" onClick={() => setAddOpen(true)}>
              <UserPlus />
              Add member
            </Button>
          </CardAction>
        ) : null}
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="space-y-3">
            {[0, 1, 2].map((item) => (
              <div key={item} className="flex items-center gap-3">
                <Skeleton className="size-9 rounded-full" />
                <div className="flex-1 space-y-1.5">
                  <Skeleton className="h-4 w-32" />
                  <Skeleton className="h-3 w-48" />
                </div>
              </div>
            ))}
          </div>
        ) : isError ? (
          <InlineAlert message={getErrorMessage(error)} />
        ) : members && members.length > 0 ? (
          <ul className="divide-y">
            {members.map((member) => {
              const isProjectOwner = member.user_id === project.owner_id;
              return (
                <li
                  key={member.user_id}
                  className="flex items-center gap-3 py-3 first:pt-0 last:pb-0"
                >
                  <Avatar className="size-9">
                    <AvatarFallback className="text-xs">
                      {getInitials(member.user.name)}
                    </AvatarFallback>
                  </Avatar>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="truncate text-sm font-medium">{member.user.name}</span>
                      {isProjectOwner ? (
                        <Badge variant="outline" className="text-[10px] uppercase">
                          Owner
                        </Badge>
                      ) : null}
                    </div>
                    <p className="truncate text-xs text-muted-foreground">{member.user.email}</p>
                  </div>
                  <span className="hidden text-xs text-muted-foreground sm:block">
                    Joined {formatDate(member.joined_at)}
                  </span>
                  {isOwner && !isProjectOwner ? (
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Remove ${member.user.name}`}
                      onClick={() => setRemoveTarget(member)}
                    >
                      <Trash2 className="text-muted-foreground" />
                    </Button>
                  ) : null}
                </li>
              );
            })}
          </ul>
        ) : (
          <div className="flex flex-col items-center gap-2 py-6 text-center">
            <p className="text-sm font-medium">No members found</p>
            <Button variant="outline" size="sm" onClick={() => refetch()}>
              Refresh
            </Button>
          </div>
        )}
      </CardContent>

      {isOwner ? (
        <AddMemberDialog projectId={project.id} open={addOpen} onOpenChange={setAddOpen} />
      ) : null}

      <ConfirmDialog
        open={Boolean(removeTarget)}
        onOpenChange={(open) => {
          if (!open) setRemoveTarget(null);
        }}
        title="Remove member"
        description={
          removeTarget
            ? `Remove ${removeTarget.user.name} from this project? They will lose access to all project tasks. Members with non-completed assigned tasks cannot be removed.`
            : ""
        }
        confirmLabel="Remove member"
        pendingLabel="Removing..."
        onConfirm={handleRemove}
      />
    </Card>
  );
}
