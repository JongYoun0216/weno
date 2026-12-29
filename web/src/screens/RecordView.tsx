import { useCallback, useEffect, useRef, useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Delete02Icon } from "@hugeicons/core-free-icons";
import { ScheduleReview } from "@/components/ScheduleReview";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Chip, Panel, Working } from "@/components/ui/panel";
import { Segmented } from "@/components/ui/segmented";
import {
  api,
  clock,
  duration,
  getJSON,
  KIND,
  type Candidate,
  type Session,
  type Summary,
} from "@/lib/api";
import { useApp, useShell } from "@/lib/app";
import { navigate } from "@/lib/router";
import { FillTab } from "@/record/FillTab";
import { ScheduleTab } from "@/record/ScheduleTab";
import { SummaryTab } from "@/record/SummaryTab";

type Tab = "summary" | "fill" | "schedule";

export function RecordView({ id }: { id: string }) {
  const { refreshSessions, toast, fail, pendingStart } = useApp();
  const [session, setSession] = useState<Session | null>(null);
  const [title, setTitle] = useState("");
  const [tab, setTab] = useState<Tab>("summary");
  const [streamHtml, setStreamHtml] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [confirming, setConfirming] = useState(false);
  const streaming = useRef(false);

  // 이 화면은 기록 제목을 직접 그리므로 틀의 제목은 숨긴다.
  useShell({ hideHeader: true, windowTitle: session?.title });

  const loadCandidates = useCallback(async () => {
    const { items } = await getJSON<{ items: Candidate[] }>(`/api/sessions/${id}/schedule`);
    setCandidates(items);
    return items;
  }, [id]);

  const startSummary = useCallback(async () => {
    if (streaming.current) return;
    streaming.current = true;
    setTab("summary");
    setStreamHtml("");
    let text = "";
    let timer: number | null = null;
    let finished: Summary | null = null;

    // 글 조각이 올 때마다 그리면 너무 잦으니 잠깐씩 모아서 그린다.
    const renderSoon = () => {
      if (timer !== null) return;
      timer = window.setTimeout(async () => {
        timer = null;
        try {
          const { html } = await getJSON<{ html: string }>("/api/render", { json: { markdown: text } });
          if (streaming.current) setStreamHtml(html);
        } catch {
          // 미리 보기 한 번이 빠져도 다음 조각에서 다시 그린다
        }
      }, 350);
    };
    const handle = (chunk: string) => {
      const name = chunk.match(/^event: (.+)$/m)?.[1];
      const data = JSON.parse(chunk.match(/^data: (.+)$/m)?.[1] ?? "{}");
      if (name === "delta") {
        text += data.text;
        renderSoon();
      } else if (name === "done") {
        finished = data.summary as Summary;
      } else if (name === "error") {
        toast(data.message, "error");
      }
    };

    try {
      const response = await api(`/api/sessions/${id}/summarize`, { method: "POST" });
      const reader = response.body!.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        let cut: number;
        while ((cut = buffer.indexOf("\n\n")) !== -1) {
          handle(buffer.slice(0, cut));
          buffer = buffer.slice(cut + 2);
        }
      }
    } catch (problem) {
      fail(problem);
    }
    if (timer !== null) window.clearTimeout(timer);
    streaming.current = false;
    setStreamHtml(null);
    const summary = finished as Summary | null;
    setSession((current) => (current ? { ...current, busy: false, ...(summary ? { summary, fills: null } : {}) } : current));
    refreshSessions().catch(() => {});
    if (!summary) return;
    // 정리가 끝나면 거기서 나온 일정을 바로 확인받는다. 확인 전에는 달력에 넣지 않는다.
    try {
      const items = await loadCandidates();
      if (items.some((item) => !item.saved)) setConfirming(true);
    } catch (problem) {
      fail(problem);
    }
  }, [id, toast, fail, refreshSessions, loadCandidates]);

  // 기록 불러오기. 방금 만든 기록이면 정리를 바로 시작한다.
  useEffect(() => {
    let alive = true;
    getJSON<Session>(`/api/sessions/${id}`)
      .then((loaded) => {
        if (!alive) return;
        setSession(loaded);
        setTitle(loaded.title);
        if (pendingStart.current === id) {
          pendingStart.current = null;
          void startSummary();
        }
      })
      .catch((problem) => {
        fail(problem);
        navigate("#/records");
      });
    return () => {
      alive = false;
    };
  }, [id, fail, pendingStart, startSummary]);

  // 다른 화면에 갔다 왔는데 서버가 아직 정리 중이면 끝날 때까지 기다린다.
  const busy = session?.busy ?? false;
  useEffect(() => {
    if (!busy || streaming.current) return;
    const timer = window.setInterval(async () => {
      try {
        const latest = await getJSON<Session>(`/api/sessions/${id}`);
        if (!latest.busy) setSession(latest);
      } catch {
        // 다음 차례에 다시 본다
      }
    }, 2000);
    return () => window.clearInterval(timer);
  }, [busy, id]);

  // 정리본이 바뀌면 일정 후보도 다시 읽는다.
  const markdown = session?.summary?.markdown;
  useEffect(() => {
    if (markdown === undefined) {
      setCandidates([]);
      return;
    }
    loadCandidates().catch(() => {});
  }, [markdown, loadCandidates]);

  if (!session) return <Working>기록을 불러오고 있습니다.</Working>;

  const stats = session.transcript.stats;
  // 안내와 숫자에는 일정만 센다. 액션 아이템 마감은 고를 수 있게만 보여 준다.
  const pending = candidates.filter((item) => !item.saved && item.kind === "event").length;

  async function rename() {
    const value = title.trim();
    if (!session || !value || value === session.title) {
      setTitle(session?.title ?? "");
      return;
    }
    try {
      setSession(await getJSON<Session>(`/api/sessions/${id}`, { method: "PATCH", json: { title: value } }));
      await refreshSessions();
    } catch (problem) {
      fail(problem);
    }
  }

  async function remove() {
    if (!session) return;
    if (!window.confirm(`"${session.title}" 기록을 지울까요? 정리본과 올린 파일이 함께 지워지고 되돌릴 수 없습니다.`)) return;
    try {
      await api(`/api/sessions/${id}`, { method: "DELETE" });
      await refreshSessions();
      navigate("#/records");
    } catch (problem) {
      fail(problem);
    }
  }

  return (
    <div className="thin-scroll flex h-full min-h-0 flex-col gap-3 max-lg:overflow-y-auto">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            onBlur={rename}
            onKeyDown={(event) => {
              if (event.key === "Enter") event.currentTarget.blur();
            }}
            aria-label="기록 제목"
            title="눌러서 제목 고치기"
            spellCheck={false}
            className="-ml-1.5 w-full truncate rounded-md bg-transparent px-1.5 py-0.5 text-2xl font-semibold tracking-tight outline-none transition-colors hover:bg-muted/60 focus:bg-muted/60"
          />
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <Chip>{KIND[session.kind]}</Chip>
            {duration(stats.duration_sec) && <Chip>녹음 {duration(stats.duration_sec)}</Chip>}
            {stats.speakers.length > 0 && <Chip>화자 {stats.speakers.length}명</Chip>}
            <Chip>전사본 {stats.raw_chars.toLocaleString()}자</Chip>
            {session.references.map((ref) => (
              <Chip key={ref.name}>참고자료 {ref.name}</Chip>
            ))}
            <Chip>정리 1회 입력 약 {session.estimated_input.toLocaleString()} 토큰 예상</Chip>
          </div>
        </div>
        <Button variant="destructive" size="sm" onClick={remove}>
          <HugeiconsIcon icon={Delete02Icon} size={13} />
          기록 삭제
        </Button>
      </div>

      <div className="grid gap-3 lg:min-h-0 lg:flex-1 lg:grid-cols-[minmax(260px,2fr)_3fr]">
        <Panel
          title="전사본"
          className="max-lg:h-[45vh] lg:min-h-0"
          bodyClassName="thin-scroll min-h-0 flex-1 overflow-y-auto"
        >
          <div className="flex flex-col gap-3">
            {session.transcript.utterances.map((utterance, index) => (
              <div key={index}>
                {(utterance.speaker || utterance.start != null) && (
                  <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                    {utterance.speaker && <span className="font-semibold text-foreground">{utterance.speaker}</span>}
                    {utterance.start != null && <span className="tabular-nums">{clock(utterance.start)}</span>}
                  </div>
                )}
                <p className="text-sm leading-relaxed whitespace-pre-wrap">{utterance.text}</p>
              </div>
            ))}
          </div>
        </Panel>

        <section className="flex flex-col overflow-hidden rounded-xl border border-border/60 bg-background/50 max-lg:min-h-[60vh] lg:min-h-0">
          <div className="flex items-center border-b border-border/60 bg-muted/30 px-2 py-1.5">
            <Segmented
              id="record-tab"
              label="기록에서 할 일"
              value={tab}
              onChange={setTab}
              options={[
                { value: "summary", label: "정리본" },
                { value: "fill", label: "양식 파일 완성" },
                { value: "schedule", label: "일정", badge: pending ? String(pending) : undefined },
              ]}
            />
          </div>
          <div className="thin-scroll min-h-0 flex-1 overflow-y-auto p-4">
            {tab === "summary" && (
              <SummaryTab
                session={session}
                streamHtml={streamHtml}
                onStart={startSummary}
                onChange={setSession}
                pendingSchedule={pending}
                onReviewSchedule={() => setConfirming(true)}
              />
            )}
            {tab === "fill" && <FillTab session={session} onChange={setSession} />}
            {tab === "schedule" && (
              <ScheduleTab session={session} candidates={candidates} onReload={() => void loadCandidates().catch(fail)} />
            )}
          </div>
        </section>
      </div>

      <Dialog
        open={confirming}
        onClose={() => setConfirming(false)}
        title={`이 ${KIND[session.kind]}에서 일정을 찾았습니다`}
        description="맞는지 확인하고 고친 뒤 달력에 등록하세요. 등록을 누르기 전에는 아무것도 저장되지 않습니다."
        className="max-w-2xl"
      >
        <ScheduleReview
          sessionId={session.id}
          items={candidates}
          onSaved={() => {
            setConfirming(false);
            void loadCandidates().catch(fail);
          }}
          extraActions={
            <Button variant="outline" onClick={() => setConfirming(false)}>
              나중에
            </Button>
          }
        />
      </Dialog>
    </div>
  );
}
