import * as React from "react";
import { cn } from "@/lib/utils";

/** 머리띠가 달린 상자. bento-card 안의 목록 상자와 같은 모양이다. */
export function Panel({
  title,
  action,
  className,
  bodyClassName,
  children,
}: {
  title: string;
  action?: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  children: React.ReactNode;
}) {
  return (
    <section className={cn("flex flex-col overflow-hidden rounded-xl border border-border/60 bg-background/50", className)}>
      <div className="flex min-h-11 items-center justify-between gap-2 border-b border-border/60 bg-muted/30 px-4 py-2">
        <h4 className="text-sm font-semibold text-muted-foreground">{title}</h4>
        {action}
      </div>
      <div className={cn("p-4", bodyClassName)}>{children}</div>
    </section>
  );
}

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-block h-3.5 w-3.5 shrink-0 animate-spin rounded-full border-2 border-border border-t-primary motion-reduce:animate-none",
        className,
      )}
    />
  );
}

export function Working({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 text-sm text-muted-foreground" role="status">
      <Spinner />
      {children}
    </div>
  );
}

export function Notice({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("rounded-lg border border-amber-300/60 bg-amber-50 px-3 py-2 text-sm text-amber-900", className)}>
      {children}
    </div>
  );
}

export function Chip({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-md border border-border/60 bg-muted px-2 py-1 text-xs leading-none text-muted-foreground">
      {children}
    </span>
  );
}
