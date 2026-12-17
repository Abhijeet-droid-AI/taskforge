import { SquareKanban } from "lucide-react";

export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center bg-muted/30 p-4 sm:p-6">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <span className="flex size-11 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <SquareKanban className="size-6" />
          </span>
          <h1 className="text-xl font-semibold tracking-tight">TaskForge</h1>
          <p className="text-sm text-muted-foreground">
            Plan projects, track tasks, and keep your team in sync.
          </p>
        </div>
        {children}
      </div>
    </div>
  );
}
