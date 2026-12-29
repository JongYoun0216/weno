import { useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Add01Icon, Calendar03Icon } from "@hugeicons/core-free-icons";
import { EventDialog, type EventDraft } from "@/components/EventDialog";
import { ScheduleReview } from "@/components/ScheduleReview";
import { Button } from "@/components/ui/button";
import { KIND, type Candidate, type Session } from "@/lib/api";
import { navigate } from "@/lib/router";

/** 정리본에서 찾은 일정을 확인받아 달력에 등록하는 탭. */
export function ScheduleTab({
  session,
  candidates,
  onReload,
}: {
  session: Session;
  candidates: Candidate[];
  onReload: () => void;
}) {
  const [draft, setDraft] = useState<EventDraft | null>(null);

  if (!session.summary) {
    return (
      <p className="py-12 text-center text-sm text-muted-foreground">
        정리본을 먼저 만들면 {KIND[session.kind]}에서 나온 일정을 찾아 확인받습니다.
      </p>
    );
  }

  const actions = (
    <>
      <Button variant="ghost" onClick={() => navigate("#/calendar")}>
        <HugeiconsIcon icon={Calendar03Icon} size={14} />
        달력 보기
      </Button>
      <Button variant="outline" onClick={() => setDraft({ session_id: session.id })}>
        <HugeiconsIcon icon={Add01Icon} size={14} />
        일정 직접 추가
      </Button>
    </>
  );

  return (
    <div className="flex flex-col gap-3">
      {candidates.length ? (
        <>
          <p className="text-xs text-muted-foreground">
            정리본에서 찾은 일정과 액션 아이템 마감입니다. 맞는지 확인하고 고친 뒤 달력에 등록하세요. 등록을 누르기
            전에는 아무것도 저장되지 않습니다.
          </p>
          <ScheduleReview sessionId={session.id} items={candidates} onSaved={onReload} extraActions={actions} />
        </>
      ) : (
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border px-4 py-10 text-center">
          <p className="text-sm text-muted-foreground">
            이 정리본에서 찾은 일정이 없습니다.
            <br />
            날짜가 정해진 약속이 나오면 정리가 끝날 때 확인 창이 자동으로 뜹니다.
          </p>
          <div className="flex flex-wrap justify-center gap-2">{actions}</div>
        </div>
      )}
      <EventDialog draft={draft} onClose={() => setDraft(null)} />
    </div>
  );
}
