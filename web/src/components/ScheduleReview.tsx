import { useEffect, useState, type ReactNode } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Tick02Icon } from "@hugeicons/core-free-icons";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { getJSON, type Candidate } from "@/lib/api";
import { useApp } from "@/lib/app";
import { cn } from "@/lib/utils";

interface Row extends Candidate {
  checked: boolean;
}

/**
 * 정리본에서 찾은 일정을 보여 주고, 사용자가 고르고 고친 것만 달력에 등록한다.
 * 등록 단추를 누르기 전에는 아무것도 저장하지 않는다.
 */
export function ScheduleReview({
  sessionId,
  items,
  onSaved,
  extraActions,
}: {
  sessionId: string;
  items: Candidate[];
  onSaved: () => void;
  extraActions?: ReactNode;
}) {
  const { refreshEvents, toast } = useApp();
  const [rows, setRows] = useState<Row[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // 날짜가 정해진 일정만 처음부터 골라 둔다. 날짜가 없는 것은 사용자가 날짜를 넣고 골라야 하고,
    // 액션 아이템 마감은 수가 많을 수 있어 필요한 것만 사용자가 고른다.
    setRows(items.map((item) => ({ ...item, checked: !item.saved && item.kind === "event" && Boolean(item.date) })));
    setError("");
  }, [items]);

  const change = (key: string, patch: Partial<Row>) => {
    setRows((list) => list.map((row) => (row.key === key ? { ...row, ...patch } : row)));
    setError("");
  };
  const chosen = rows.filter((row) => row.checked && !row.saved);

  async function save() {
    if (!chosen.length) {
      setError("달력에 등록할 일정을 하나 이상 골라 주세요.");
      return;
    }
    if (chosen.some((row) => !row.title.trim() || !row.date)) {
      setError("고른 일정 중에 이름이나 날짜가 빈 것이 있습니다. 채우거나 체크를 풀어 주세요.");
      return;
    }
    setBusy(true);
    try {
      for (const row of chosen) {
        await getJSON("/api/events", {
          json: { title: row.title, date: row.date, time: row.time, note: row.note, session_id: sessionId, source_key: row.key },
        });
      }
      await refreshEvents();
      toast(`일정 ${chosen.length}건을 달력에 등록했습니다.`);
      onSaved();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    }
    setBusy(false);
  }

  return (
    <div className="flex flex-col gap-3">
      <ul className="flex flex-col gap-2">
        {rows.map((row) => (
          <li
            key={row.key}
            className={cn(
              "rounded-xl border p-2.5 transition-colors",
              row.saved ? "border-border/50 bg-muted/40" : row.checked ? "border-primary/25 bg-primary/[0.03]" : "border-border/60",
            )}
          >
            <div className="flex items-center gap-2.5">
              {row.saved ? (
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-emerald-500/15 text-emerald-700">
                  <HugeiconsIcon icon={Tick02Icon} size={13} />
                </span>
              ) : (
                <input
                  type="checkbox"
                  checked={row.checked}
                  onChange={(event) => change(row.key, { checked: event.target.checked })}
                  aria-label={`${row.title}을 달력에 등록할 일정으로 고르기`}
                  className="h-4 w-4 shrink-0 accent-[var(--primary)]"
                />
              )}
              <Input
                value={row.title}
                disabled={row.saved}
                onChange={(event) => change(row.key, { title: event.target.value })}
                aria-label="일정 이름"
                className="min-w-0 flex-1 font-medium"
              />
              {row.kind === "action" && !row.saved && (
                <span className="shrink-0 rounded-md border border-border/60 bg-muted px-2 py-1 text-xs leading-none text-muted-foreground">
                  액션 아이템 마감
                </span>
              )}
              {row.saved && <span className="shrink-0 text-xs text-emerald-700">달력에 등록됨</span>}
            </div>
            <div className="mt-2 grid grid-cols-2 gap-2 pl-[30px] sm:grid-cols-[minmax(0,10rem)_minmax(0,9.5rem)_minmax(0,1fr)]">
              <Input
                type="date"
                value={row.date}
                disabled={row.saved}
                onChange={(event) => change(row.key, { date: event.target.value, checked: row.checked || Boolean(event.target.value) })}
                aria-label="날짜"
                className={cn(!row.date && !row.saved && "border-amber-400")}
              />
              <Input
                type="time"
                value={row.time}
                disabled={row.saved}
                onChange={(event) => change(row.key, { time: event.target.value })}
                aria-label="시간"
              />
              <Input
                value={row.note}
                disabled={row.saved}
                onChange={(event) => change(row.key, { note: event.target.value })}
                placeholder="메모"
                aria-label="메모"
                className="max-sm:col-span-2"
              />
            </div>
            {!row.date && !row.saved && (
              <p className="mt-1.5 pl-[30px] text-xs text-amber-700">날짜가 정해지지 않았습니다. 날짜를 고르면 등록할 수 있습니다.</p>
            )}
          </li>
        ))}
      </ul>
      <p aria-live="polite" className="min-h-4 text-xs text-destructive">
        {error}
      </p>
      <div className="flex flex-wrap items-center justify-end gap-2">
        {extraActions}
        <Button onClick={save} disabled={busy || rows.every((row) => row.saved)}>
          {chosen.length ? `고른 ${chosen.length}건 달력에 등록` : "달력에 등록"}
        </Button>
      </div>
    </div>
  );
}
