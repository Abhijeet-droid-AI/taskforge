"use client";

import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
} from "@tanstack/react-query";

import { apiFetch } from "@/lib/api";
import type { ProjectFormInput } from "@/lib/schemas";
import type {
  AuthResponse,
  DashboardStats,
  Member,
  Project,
  Task,
  TaskListResponse,
  TaskPriority,
  TaskStatus,
  User,
} from "@/lib/types";

export type TaskFilters = {
  search?: string;
  status?: TaskStatus;
  priority?: TaskPriority;
  page: number;
  page_size: number;
};

export type TaskCreateInput = {
  title: string;
  description: string;
  assignee_id: string | null;
  priority: TaskPriority;
  due_date: string | null;
};

export type TaskUpdateInput = Partial<TaskCreateInput>;

export const queryKeys = {
  me: ["me"] as const,
  dashboard: ["dashboard"] as const,
  projects: ["projects"] as const,
  project: (projectId: string) => ["projects", projectId] as const,
  members: (projectId: string) => ["projects", projectId, "members"] as const,
  tasks: (projectId: string, filters: TaskFilters) =>
    ["projects", projectId, "tasks", filters] as const,
  projectTasksPrefix: (projectId: string) => ["projects", projectId, "tasks"] as const,
  task: (taskId: string) => ["tasks", taskId] as const,
};

function buildTasksPath(projectId: string, filters: TaskFilters): string {
  const params = new URLSearchParams();
  if (filters.search) params.set("search", filters.search);
  if (filters.status) params.set("status", filters.status);
  if (filters.priority) params.set("priority", filters.priority);
  params.set("page", String(filters.page));
  params.set("page_size", String(filters.page_size));
  return `/projects/${projectId}/tasks?${params.toString()}`;
}

// --------------------------------------------------------------------------- auth

export function useCurrentUser() {
  return useQuery({
    queryKey: queryKeys.me,
    queryFn: () => apiFetch<User>("/auth/me"),
    retry: false,
    staleTime: 60_000,
  });
}

export function useLogin() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: { email: string; password: string }) =>
      apiFetch<AuthResponse>("/auth/login", { method: "POST", body: data }),
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.me, data.user);
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
    },
  });
}

export function useRegister() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: { name: string; email: string; password: string }) =>
      apiFetch<AuthResponse>("/auth/register", { method: "POST", body: data }),
    onSuccess: (data) => {
      queryClient.setQueryData(queryKeys.me, data.user);
    },
  });
}

export function useLogout() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => apiFetch<void>("/auth/logout", { method: "POST" }),
    onSettled: () => {
      queryClient.clear();
    },
  });
}

// --------------------------------------------------------------------------- dashboard

export function useDashboard() {
  return useQuery({
    queryKey: queryKeys.dashboard,
    queryFn: () => apiFetch<DashboardStats>("/dashboard"),
  });
}

// --------------------------------------------------------------------------- projects

export function useProjects() {
  return useQuery({
    queryKey: queryKeys.projects,
    queryFn: () => apiFetch<Project[]>("/projects"),
  });
}

export function useProject(projectId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.project(projectId ?? ""),
    queryFn: () => apiFetch<Project>(`/projects/${projectId}`),
    enabled: Boolean(projectId),
  });
}

export function useProjectMembers(projectId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.members(projectId ?? ""),
    queryFn: () => apiFetch<Member[]>(`/projects/${projectId}/members`),
    enabled: Boolean(projectId),
  });
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ProjectFormInput) =>
      apiFetch<Project>("/projects", { method: "POST", body: data }),
    onSuccess: (project) => {
      queryClient.setQueryData(queryKeys.project(project.id), project);
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
    },
  });
}

export function useUpdateProject(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ProjectFormInput) =>
      apiFetch<Project>(`/projects/${projectId}`, { method: "PATCH", body: data }),
    onSuccess: (project) => {
      queryClient.setQueryData(queryKeys.project(projectId), project);
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
    },
  });
}

export function useDeleteProject() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (projectId: string) =>
      apiFetch<void>(`/projects/${projectId}`, { method: "DELETE" }),
    onSuccess: (_data, projectId) => {
      queryClient.removeQueries({ queryKey: queryKeys.project(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projects });
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
    },
  });
}

export function useAddMember(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (email: string) =>
      apiFetch<Member>(`/projects/${projectId}/members`, {
        method: "POST",
        body: { email },
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.members(projectId) });
    },
  });
}

export function useRemoveMember(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      apiFetch<void>(`/projects/${projectId}/members/${userId}`, { method: "DELETE" }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.members(projectId) });
    },
  });
}

// --------------------------------------------------------------------------- tasks

export function useTasks(projectId: string, filters: TaskFilters) {
  return useQuery({
    queryKey: queryKeys.tasks(projectId, filters),
    queryFn: () => apiFetch<TaskListResponse>(buildTasksPath(projectId, filters)),
    placeholderData: keepPreviousData,
  });
}

export function useTask(taskId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.task(taskId ?? ""),
    queryFn: () => apiFetch<Task>(`/tasks/${taskId}`),
    enabled: Boolean(taskId),
  });
}

function invalidateTaskViews(
  queryClient: ReturnType<typeof useQueryClient>,
  task: Task,
) {
  queryClient.setQueryData(queryKeys.task(task.id), task);
  void queryClient.invalidateQueries({ queryKey: queryKeys.projectTasksPrefix(task.project_id) });
  void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
}

export function useCreateTask(projectId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: TaskCreateInput) =>
      apiFetch<Task>(`/projects/${projectId}/tasks`, { method: "POST", body: data }),
    onSuccess: (task) => {
      invalidateTaskViews(queryClient, task);
    },
  });
}

export function useUpdateTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, data }: { taskId: string; data: TaskUpdateInput }) =>
      apiFetch<Task>(`/tasks/${taskId}`, { method: "PATCH", body: data }),
    onSuccess: (task) => {
      invalidateTaskViews(queryClient, task);
    },
  });
}

export function useTransitionTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId, status }: { taskId: string; status: TaskStatus }) =>
      apiFetch<Task>(`/tasks/${taskId}/status`, {
        method: "PATCH",
        body: { status },
      }),
    onSuccess: (task) => {
      invalidateTaskViews(queryClient, task);
    },
  });
}

export function useDeleteTask() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ taskId }: { taskId: string; projectId: string }) =>
      apiFetch<void>(`/tasks/${taskId}`, { method: "DELETE" }),
    onSuccess: (_data, variables) => {
      queryClient.removeQueries({ queryKey: queryKeys.task(variables.taskId) });
      void queryClient.invalidateQueries({
        queryKey: queryKeys.projectTasksPrefix(variables.projectId),
      });
      void queryClient.invalidateQueries({ queryKey: queryKeys.dashboard });
    },
  });
}
