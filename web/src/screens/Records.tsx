import { useEffect } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { BookOpen01Icon, CircleArrowUpRight02Icon, UserGroupIcon } from "@hugeicons/core-free-icons";
import { Button } from "@/components/ui/button";
import { Chip, Panel } from "@/components/ui/panel";
import { duration, KIND, when } from "@/lib/api";
import { useApp } from "@/lib/app";

export function Records() {
  const { sessions, refreshSessions, fail } = useApp();

  useEffect(() => {
    refreshSessions().catch(fail);
  }, [refreshSessions, fail]);

  return (
    <div className="thin-scroll h-full overflow-y-auto pr-1">
      <Panel title={`정리한 기록 ${sessions.length}건`} bodyClassName="p-1" className="mb-8">
        {sessions.length === 0 ? (
          <div className="flex flex-col items-center gap-3 px-4 py-12 text-center">
            <p className="text-sm text-muted-foreground">아직 정리한 기록이 없습니다.</p>
            <Button onClick={() => (window.location.hash = "#/new")}>새 정리 시작</Button>
          </div>
        ) : (
          <ul className="flex flex-col gap-0.5">
            {sessions.map((session) => (
              <li key={session.id}>
                <a
                  href={`#/s/${session.id}`}
                  className="group flex items-center gap-3 rounded-lg p-2.5 transition-colors hover:bg-muted/40"
                >
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border/60 bg-muted/50 text-muted-foreground transition-colors group-hover:bg-primary/5 group-hover:text-primary">
                    <HugeiconsIcon icon={session.kind === "meeting" ? UserGroupIcon : BookOpen01Icon} size={16} />
                  </div>
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <span className="truncate text-sm font-medium text-foreground">{session.title}</span>
                    <span className="flex flex-wrap items-center gap-1.5">
                      <Chip>{KIND[session.kind]}</Chip>
                      {duration(session.duration_sec) && <Chip>녹음 {duration(session.duration_sec)}</Chip>}
                      {!session.has_summary && <Chip>정리 전</Chip>}
                      {session.template && <Chip>양식 {session.template}</Chip>}
                      <span className="text-xs text-muted-foreground tabular-nums">{when(session.created_at)}</span>
                    </span>
                  </div>
                  <HugeiconsIcon
                    icon={CircleArrowUpRight02Icon}
                    size={16}
                    className="shrink-0 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100"
                  />
                </a>
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
