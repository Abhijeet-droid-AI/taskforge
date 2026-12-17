export type User = {
  id: string;
  email: string;
  name: string;
  created_at: string;
  updated_at: string;
};

export type Project = {
  id: string;
  name: string;
  description: string;
  owner_id: string;
  created_at: string;
  updated_at: string;
  owner: User;
};

export type Member = {
  project_id: string;
  user_id: string;
  joined_at: string;
  user: User;
};

export type TaskStatus = "todo" | "in_progress" | "completed";

export type TaskPriority = "low" | "medium" | "high";

export type Task = {
  id: string;
  project_id: string;
  title: string;
  description: string;
  creator_id: string;
  assignee_id: string | null;
  priority: TaskPriority;
  status: TaskStatus;
  due_date: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
  creator: User;
  assignee: User | null;
};

export type TaskListResponse = {
  items: Task[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
};

export type DashboardStats = {
  total_projects: number;
  active_projects: number;
  total_tasks: number;
  completed_tasks: number;
  pending_tasks: number;
};

export type AuthResponse = {
  user: User;
};

export type ApiErrorDetail = {
  field?: string;
  message: string;
};

export type ApiErrorPayload = {
  error: {
    code: string;
    message: string;
    details?: ApiErrorDetail[];
  };
  request_id: string;
};
