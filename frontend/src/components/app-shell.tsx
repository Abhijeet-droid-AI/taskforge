"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { toast } from "sonner";
import {
  ChevronDown,
  FolderKanban,
  LayoutDashboard,
  LogOut,
  SquareKanban,
} from "lucide-react";

import { FullPageLoader } from "@/components/states";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { getInitials } from "@/lib/format";
import { useCurrentUser, useLogout } from "@/lib/queries";
import { cn } from "@/lib/utils";

function NavLink({
  href,
  active,
  icon: Icon,
  children,
}: {
  href: string;
  active: boolean;
  icon: typeof LayoutDashboard;
  children: React.ReactNode;
}) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={cn(
        "inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm font-medium transition-colors",
        active
          ? "bg-secondary text-secondary-foreground"
          : "text-muted-foreground hover:bg-muted hover:text-foreground",
      )}
    >
      <Icon className="size-4" />
      {children}
    </Link>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const { data: user, isLoading, isError } = useCurrentUser();
  const logout = useLogout();

  useEffect(() => {
    if (!isLoading && (isError || !user)) {
      router.replace("/login");
    }
  }, [isError, isLoading, router, user]);

  if (isLoading || isError || !user) {
    return <FullPageLoader label="Checking your session..." />;
  }

  const handleLogout = async () => {
    try {
      await logout.mutateAsync();
    } catch {
      // The cookie is cleared on the server even when the token is expired.
    } finally {
      toast.success("You have been signed out.");
      router.replace("/login");
    }
  };

  const projectsActive =
    pathname === "/projects" ||
    pathname.startsWith("/projects/") ||
    pathname.startsWith("/tasks/");

  return (
    <div className="flex min-h-svh flex-col">
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur">
        <div className="mx-auto flex h-14 w-full max-w-6xl items-center justify-between gap-3 px-4">
          <div className="flex min-w-0 items-center gap-4 sm:gap-6">
            <Link
              href="/dashboard"
              className="flex shrink-0 items-center gap-2 font-semibold tracking-tight"
            >
              <span className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <SquareKanban className="size-4" />
              </span>
              <span>TaskForge</span>
            </Link>
            <nav className="flex items-center gap-1" aria-label="Main navigation">
              <NavLink href="/dashboard" active={pathname === "/dashboard"} icon={LayoutDashboard}>
                Dashboard
              </NavLink>
              <NavLink href="/projects" active={projectsActive} icon={FolderKanban}>
                Projects
              </NavLink>
            </nav>
          </div>

          <DropdownMenu>
            <DropdownMenuTrigger
              render={
                <Button variant="ghost" className="h-9 max-w-52 gap-2 px-2" />
              }
            >
              <Avatar className="size-7">
                <AvatarFallback className="text-xs">{getInitials(user.name)}</AvatarFallback>
              </Avatar>
              <span className="hidden truncate text-sm font-medium sm:inline">
                {user.name}
              </span>
              <ChevronDown className="size-4 text-muted-foreground" />
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-56">
              <DropdownMenuGroup>
                <DropdownMenuLabel className="flex flex-col gap-0.5">
                  <span className="truncate text-sm font-medium">{user.name}</span>
                  <span className="truncate text-xs font-normal text-muted-foreground">
                    {user.email}
                  </span>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={handleLogout} disabled={logout.isPending}>
                  <LogOut className="size-4" />
                  Sign out
                </DropdownMenuItem>
              </DropdownMenuGroup>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </header>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:py-8">{children}</main>
    </div>
  );
}
