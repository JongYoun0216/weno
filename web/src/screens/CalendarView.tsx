import { useEffect, useMemo, useState } from "react";
import { motion } from "motion/react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Add01Icon, ArrowLeft01Icon, ArrowRight01Icon, Delete02Icon, PencilEdit02Icon } from "@hugeicons/core-free-icons";
import { EventDialog, type EventDraft } from "@/components/EventDialog";
import { Button } from "@/components/ui/button";
import { Panel } from "@/components/ui/panel";
import { api, fromIso, isoDate, longDate, WEEKDAYS, type CalendarEvent } from "@/lib/api";
import { useApp, useShell } from "@/lib/app";
import { cn } from "@/lib/utils";

function EventRow({ event, onEdit, onDelete }: { event: CalendarEvent; onEdit: () => void; onDelete: () => void }) {
  return (
    <li className="group flex items-start gap-2.5 rounded-lg p-2 transition-colors hover:bg-muted/40">
      <span className="mt-0.5 w-12 shrink-0 text-xs text-muted-foreground tabular-nums">{event.time || "종일"}</span>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="text-sm leading-snug font-medium text-foreground">{event.title}</span>
        {event.note && <span className="text-xs leading-snug text-muted-foreground">{event.note}</span>}
        {event.session_id && (
          <a href={`#/s/${event.session_id}`} className="w-fit text-xs text-muted-foreground underline underline-offset-2 hover:text-foreground">
            {event.session_title}에서 나온 일정
          </a>
        )}
      </div>
      <div className="flex shrink-0 gap-0.5 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100">
          <button
            type="button"
            aria-label={`${event.title} 고치기`}
            onClick={onEdit}
            className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            <HugeiconsIcon icon={PencilEdit02Icon} size={13} />
          </button>
          <button
            type="button"
            aria-label={`${event.title} 지우기`}
            onClick={onDelete}
            className="rounded-md p-1.5 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
          >
            <HugeiconsIcon icon={Delete02Icon} size={13} />
          </button>
      </div>
    </li>
  );
}

export function CalendarView() {
  const { events, refreshEvents, fail, toast } = useApp();
  const today = isoDate(new Date());
  const [cursor, setCursor] = useState(() => {
    const now = new Date();
    return { year: now.getFullYear(), month: now.getMonth() };
  });
  const [selected, setSelected] = useState(today);
  const [draft, setDraft] = useState<EventDraft | null>(null);

  useEffect(() => {
    refreshEvents().catch(fail);
  }, [refreshEvents, fail]);

  const byDate = useMemo(() => {
    const map = new Map<string, CalendarEvent[]>();
    for (const event of events) map.set(event.date, [...(map.get(event.date) ?? []), event]);
    return map;
  }, [events]);

  const days = useMemo(() => {
    const first = new Date(cursor.year, cursor.month, 1);
    const inMonth = new Date(cursor.year, cursor.month + 1, 0).getDate();
    const count = Math.ceil((first.getDay() + inMonth) / 7) * 7;
    return Array.from({ length: count }, (_, i) => new Date(cursor.year, cursor.month, 1 - first.getDay() + i));
  }, [cursor]);

  const monthPrefix = `${cursor.year}-${String(cursor.month + 1).padStart(2, "0")}`;
  const monthCount = events.filter((event) => event.date.startsWith(monthPrefix)).length;
  const upcoming = events.filter((event) => event.date >= today).slice(0, 6);
  useShell({ header: "달력", description: `${cursor.year}년 ${cursor.month + 1}월 · 일정 ${monthCount}건` });

  const move = (step: number) => {
    const next = new Date(cursor.year, cursor.month + step, 1);
    setCursor({ year: next.getFullYear(), month: next.getMonth() });
  };
  const goTo = (iso: string) => {
    const date = fromIso(iso);
    setCursor({ year: date.getFullYear(), month: date.getMonth() });
    setSelected(iso);
  };

  async function remove(event: CalendarEvent) {
    if (!window.confirm(`"${event.title}" 일정을 달력에서 지울까요?`)) return;
    try {
      await api(`/api/events/${event.id}`, { method: "DELETE" });
      await refreshEvents();
      toast("일정을 지웠습니다.");
    } catch (problem) {
      fail(problem);
    }
  }

  const selectedEvents = byDate.get(selected) ?? [];

  return (
    <div className="thin-scroll grid h-full min-h-0 gap-3 max-lg:overflow-y-auto lg:grid-cols-[minmax(0,1fr)_21rem]">
      <section className="flex min-h-[480px] flex-col overflow-hidden rounded-xl border border-border/60 bg-background/50 lg:min-h-0">
        <div className="flex items-center justify-between gap-2 border-b border-border/60 bg-muted/30 px-3 py-2">
          <div className="flex items-center gap-1">
            <button
              type="button"
              aria-label="이전 달"
              onClick={() => move(-1)}
              className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <HugeiconsIcon icon={ArrowLeft01Icon} size={15} />
            </button>
            <h4 className="min-w-28 text-center text-sm font-semibold tabular-nums">
              {cursor.year}년 {cursor.month + 1}월
            </h4>
            <button
              type="button"
              aria-label="다음 달"
              onClick={() => move(1)}
              className="rounded-md p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <HugeiconsIcon icon={ArrowRight01Icon} size={15} />
            </button>
            <Button variant="ghost" size="xs" onClick={() => goTo(today)}>
              오늘
            </Button>
          </div>
          <Button size="sm" onClick={() => setDraft({ date: selected })}>
            <HugeiconsIcon icon={Add01Icon} size={13} />
            일정 추가
          </Button>
        </div>

        <div className="grid grid-cols-7 border-b border-border/60 text-center text-xs font-medium text-muted-foreground">
          {WEEKDAYS.map((name, index) => (
            <div key={name} className={cn("py-1.5", index === 0 && "text-destructive/80")}>
              {name}
            </div>
          ))}
        </div>

        <motion.div
          key={monthPrefix}
          initial={{ opacity: 0, y: 6, filter: "blur(3px)" }}
          animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
          transition={{ duration: 0.25, ease: [0.23, 1, 0.32, 1] }}
          className="grid min-h-0 flex-1 grid-cols-7"
          style={{ gridTemplateRows: `repeat(${days.length / 7}, minmax(0, 1fr))` }}
        >
          {days.map((date) => {
            const iso = isoDate(date);
            const list = byDate.get(iso) ?? [];
            const outside = date.getMonth() !== cursor.month;
            return (
              <button
                key={iso}
                type="button"
                onClick={() => setSelected(iso)}
                onDoubleClick={() => setDraft({ date: iso })}
                aria-label={`${longDate(iso)}, 일정 ${list.length}건`}
                aria-pressed={iso === selected}
                className={cn(
                  "flex min-h-20 flex-col gap-1 overflow-hidden border-r border-b border-border/40 p-1.5 text-left transition-colors hover:bg-muted/40 [&:nth-child(7n)]:border-r-0",
                  outside && "bg-muted/20",
                  iso === selected && "bg-primary/[0.04] ring-1 ring-primary/30 ring-inset",
                )}
              >
                <span
                  className={cn(
                    "flex h-6 min-w-6 items-center justify-center self-start rounded-full px-1 text-sm tabular-nums",
                    iso === today ? "bg-primary font-semibold text-primary-foreground" : outside ? "text-muted-foreground/50" : "text-foreground",
                    iso !== today && date.getDay() === 0 && !outside && "text-destructive/80",
                  )}
                >
                  {date.getDate()}
                </span>
                {list.slice(0, 3).map((event) => (
                  <span
                    key={event.id}
                    title={event.time ? `${event.time} ${event.title}` : event.title}
                    className="w-full truncate rounded-md border border-primary/15 bg-primary/[0.07] px-1.5 py-0.5 text-xs leading-tight text-foreground"
                  >
                    {/* 칸이 좁아 이름을 먼저 보여 준다. 시간은 넓은 화면에서만 붙이고, 옆 목록에는 늘 나온다. */}
                    {event.time && <span className="mr-1 text-muted-foreground tabular-nums max-2xl:hidden">{event.time}</span>}
                    {event.title}
                  </span>
                ))}
                {list.length > 3 && <span className="px-1 text-xs text-muted-foreground">외 {list.length - 3}건</span>}
              </button>
            );
          })}
        </motion.div>
      </section>

      <div className="flex min-h-0 flex-col gap-3">
        <Panel
          title={longDate(selected)}
          className="lg:min-h-0 lg:flex-1"
          bodyClassName="thin-scroll min-h-0 flex-1 overflow-y-auto p-1"
          action={
            <Button variant="ghost" size="xs" onClick={() => setDraft({ date: selected })}>
              <HugeiconsIcon icon={Add01Icon} size={12} />이 날에 추가
            </Button>
          }
        >
          {selectedEvents.length ? (
            <ul className="flex flex-col gap-0.5">
              {selectedEvents.map((event) => (
                <EventRow key={event.id} event={event} onEdit={() => setDraft(event)} onDelete={() => remove(event)} />
              ))}
            </ul>
          ) : (
            <p className="p-2 text-xs text-muted-foreground">이 날에는 일정이 없습니다.</p>
          )}
        </Panel>

        <Panel title="다가오는 일정" bodyClassName="p-1">
          {upcoming.length ? (
            <ul className="flex flex-col gap-0.5">
              {upcoming.map((event) => (
                <li key={event.id}>
                  <button
                    type="button"
                    onClick={() => goTo(event.date)}
                    className="flex w-full items-start gap-2.5 rounded-lg p-2 text-left transition-colors hover:bg-muted/40"
                  >
                    <span className="mt-0.5 w-24 shrink-0 text-xs leading-snug text-muted-foreground tabular-nums">
                      {longDate(event.date)}
                      {event.time && <span className="block">{event.time}</span>}
                    </span>
                    <span className="min-w-0 flex-1 text-sm leading-snug font-medium text-foreground">{event.title}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="p-2 text-xs text-muted-foreground">
              다가오는 일정이 없습니다. 회의를 정리하면 거기서 나온 일정을 확인받아 여기에 넣습니다.
            </p>
          )}
        </Panel>
      </div>

      <EventDialog draft={draft} onClose={() => setDraft(null)} onSaved={goTo} />
    </div>
  );
}
