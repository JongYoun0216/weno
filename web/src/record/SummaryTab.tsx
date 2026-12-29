import { useEffect, useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Calendar03Icon, Download04Icon, SparklesIcon } from "@hugeicons/core-free-icons";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/field";
import { Notice, Working } from "@/components/ui/panel";
import { Segmented } from "@/components/ui/segmented";
import { download, getJSON, usageLine, type Session } from "@/lib/api";
import { useApp } from "@/lib/app";

export function SummaryTab({
  session,
  streamHtml,
  onStart,
  onChange,
  pendingSchedule,
  onReviewSchedule,
}: {
  session: Session;
  /** 정리 중이면 지금까지 받은 글. 아니면 null. */
  streamHtml: string | null;
  onStart: () => void;
  onChange: (session: Session) => void;
  /** 정리본에서 찾았지만 아직 달력에 등록하지 않은 일정 수 */
  pendingSchedule: number;
  onReviewSchedule: () => void;
}) {
  const { toast, fail } = useApp();
  const [mode, setMode] = useState<"view" | "edit">("view");
  const [draft, setDraft] = useState("");
  const [html, setHtml] = useState("");
  const markdown = session.summary?.markdown ?? "";

  useEffect(() => {
    if (!markdown) return;
    let alive = true;
    getJSON<{ html: string }>("/api/render", { json: { markdown } })
      .then((result) => alive && setHtml(result.html))
      .catch(fail);
    return () => {
      alive = false;
    };
  }, [markdown, fail]);

  if (streamHtml !== null || session.busy) {
    return (
      <div className="flex flex-col gap-3">
        <Working>Claude가 정리하고 있습니다. 긴 녹음은 몇 분 걸릴 수 있습니다.</Working>
        <article className="md" dangerouslySetInnerHTML={{ __html: streamHtml ?? "" }} />
      </div>
    );
  }

  if (!session.summary) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 py-12 text-center">
        <p className="text-sm text-muted-foreground">아직 정리본이 없습니다.</p>
        <Button onClick={onStart}>
          <HugeiconsIcon icon={SparklesIcon} size={15} />
          정리 시작
        </Button>
        <p className="text-xs text-muted-foreground">입력 약 {session.estimated_input.toLocaleString()} 토큰 예상</p>
      </div>
    );
  }

  /** 고친 내용이 있으면 저장한다. 실패하면 false. */
  async function saveDraft(): Promise<boolean> {
    if (mode !== "edit" || draft === markdown) return true;
    try {
      onChange(await getJSON<Session>(`/api/sessions/${session.id}/summary`, { method: "PUT", json: { markdown: draft } }));
      return true;
    } catch (problem) {
      fail(problem);
      return false;
    }
  }

  async function switchMode(next: "view" | "edit") {
    if (next === mode) return;
    if (next === "edit") setDraft(markdown);
    else if (!(await saveDraft())) return;
    setMode(next);
  }

  async function save(format: "docx" | "md") {
    if (!(await saveDraft())) return;
    try {
      toast(`${await download(`/api/sessions/${session.id}/export?format=${format}`)} 파일을 저장했습니다.`);
    } catch (problem) {
      fail(problem);
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Segmented
          id="summary-mode"
          label="정리본 보기 방식"
          value={mode}
          onChange={switchMode}
          options={[
            { value: "view", label: "보기" },
            { value: "edit", label: "고치기" },
          ]}
        />
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            if (window.confirm("정리본을 처음부터 다시 만들까요? 지금 정리본과 고친 내용은 새 것으로 바뀝니다.")) {
              setMode("view");
              onStart();
            }
          }}
        >
          다시 정리
        </Button>
        <span className="flex-1" />
        <Button variant="outline" size="sm" onClick={() => save("docx")}>
          <HugeiconsIcon icon={Download04Icon} size={13} />
          Word
        </Button>
        <Button variant="outline" size="sm" onClick={() => save("md")}>
          <HugeiconsIcon icon={Download04Icon} size={13} />
          마크다운
        </Button>
      </div>
      <p className="text-xs text-muted-foreground tabular-nums">{usageLine(session.summary)}</p>
      {session.summary.warning && <Notice>{session.summary.warning}</Notice>}

      {pendingSchedule > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-primary/20 bg-primary/[0.04] px-3 py-2">
          <span className="flex items-center gap-2 text-sm">
            <HugeiconsIcon icon={Calendar03Icon} size={15} className="text-muted-foreground" />
            달력에 등록하지 않은 일정이 {pendingSchedule}건 있습니다.
          </span>
          <Button size="sm" onClick={onReviewSchedule}>
            확인하고 등록
          </Button>
        </div>
      )}

      {mode === "edit" ? (
        <Textarea
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onBlur={() => void saveDraft()}
          spellCheck={false}
          aria-label="정리본 고치기"
          className="min-h-[55vh] font-mono text-sm"
        />
      ) : (
        <article className="md max-w-3xl" dangerouslySetInnerHTML={{ __html: html }} />
      )}
    </div>
  );
}
