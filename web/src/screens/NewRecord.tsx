import { useRef, useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Cancel01Icon, File02Icon, SparklesIcon, Upload04Icon } from "@hugeicons/core-free-icons";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { Panel, Spinner } from "@/components/ui/panel";
import { Segmented } from "@/components/ui/segmented";
import { getJSON, type Kind, type Session } from "@/lib/api";
import { useApp } from "@/lib/app";
import { navigate } from "@/lib/router";
import { cn } from "@/lib/utils";

// 유형마다 다르게 보여 주는 안내와 예시 문구.
const GUIDE: Record<Kind, { about: string; references: string; title: string; memo: string }> = {
  lecture: {
    about: "개념, 용어, 과제와 공지를 중심으로 정리합니다.",
    references: "강의자료나 용어집을 넣으면 잘못 받아쓴 용어를 바로잡는 데 씁니다. PDF, PPTX, DOCX, TXT.",
    title: "예: 운영체제 7주차",
    memo: "예: 시험에 나올 만한 부분을 자세히. 과목은 운영체제.",
  },
  meeting: {
    about: "결정 사항, 할 일, 일정을 중심으로 정리합니다.",
    references: "안건 문서나 지난 회의록을 넣으면 잘못 받아쓴 이름과 용어를 바로잡는 데 씁니다. PDF, PPTX, DOCX, TXT.",
    title: "예: 캡스톤 3차 회의",
    memo: "예: 참석자 1은 팀장, 참석자 2는 나. 내가 맡은 일과 마감을 자세히.",
  },
};

export function NewRecord() {
  const { refreshSessions, toast, fail, pendingStart } = useApp();
  const [kind, setKind] = useState<Kind>("lecture");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  const [refs, setRefs] = useState<File[]>([]);
  const [title, setTitle] = useState("");
  const [memo, setMemo] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const refInput = useRef<HTMLInputElement>(null);

  async function start() {
    if (!file && !text.trim()) {
      toast("전사본 파일을 올리거나 글을 붙여 넣어 주세요.", "error");
      return;
    }
    const form = new FormData();
    form.set("kind", kind);
    form.set("title", title);
    form.set("memo", memo);
    if (file) form.set("transcript_file", file);
    else form.set("transcript_text", text);
    refs.forEach((ref) => form.append("reference_files", ref));
    setBusy(true);
    try {
      const { session, warnings } = await getJSON<{ session: Session; warnings: string[] }>("/api/sessions", {
        method: "POST",
        body: form,
      });
      warnings.forEach((warning) => toast(warning, "error"));
      pendingStart.current = session.id;
      await refreshSessions();
      navigate(`#/s/${session.id}`);
    } catch (error) {
      fail(error);
      setBusy(false);
    }
  }

  return (
    <div className="thin-scroll h-full overflow-y-auto pr-1">
      <div className="grid gap-3 pb-8 lg:grid-cols-[3fr_2fr]">
        <Panel title="전사본" bodyClassName="flex flex-col gap-3">
          <button
            type="button"
            onClick={() => fileInput.current?.click()}
            onDragOver={(event) => {
              event.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(event) => {
              event.preventDefault();
              setDragging(false);
              if (event.dataTransfer.files[0]) setFile(event.dataTransfer.files[0]);
            }}
            className={cn(
              "flex flex-col items-center gap-1.5 rounded-xl border border-dashed px-4 py-7 text-center transition-colors",
              dragging ? "border-primary bg-primary/5" : "border-border hover:border-primary/40 hover:bg-muted/40",
            )}
          >
            <HugeiconsIcon icon={file ? File02Icon : Upload04Icon} size={20} className="text-muted-foreground" />
            <span className="text-sm font-medium text-foreground">
              {file ? file.name : "클로바노트에서 내려받은 파일 올리기"}
            </span>
            <span className="text-xs text-muted-foreground">
              {file ? "다른 파일로 바꾸려면 다시 누르세요." : "TXT 또는 DOCX. 여기로 끌어다 놓아도 됩니다."}
            </span>
          </button>
          <input
            ref={fileInput}
            type="file"
            accept=".txt,.md,.docx"
            hidden
            onChange={(event) => setFile(event.target.files?.[0] ?? null)}
          />
          {file ? (
            <Button variant="ghost" size="sm" className="self-start" onClick={() => setFile(null)}>
              파일 빼고 글로 붙여 넣기
            </Button>
          ) : (
            <>
              <div className="text-center text-xs text-muted-foreground">또는</div>
              <Textarea
                rows={9}
                value={text}
                onChange={(event) => setText(event.target.value)}
                placeholder="받아쓴 글을 여기에 붙여 넣으세요."
                aria-label="전사본 붙여 넣기"
              />
            </>
          )}
        </Panel>

        <div className="flex flex-col gap-3">
          <Panel title="유형">
            <Segmented
              id="kind"
              label="유형"
              value={kind}
              onChange={setKind}
              options={[
                { value: "lecture", label: "수업" },
                { value: "meeting", label: "회의" },
              ]}
            />
            <p className="mt-2 text-xs text-muted-foreground">{GUIDE[kind].about}</p>
          </Panel>

          <Panel
            title="참고자료 · 선택"
            action={
              <Button variant="ghost" size="xs" onClick={() => refInput.current?.click()}>
                파일 추가
              </Button>
            }
          >
            <input
              ref={refInput}
              type="file"
              accept=".pdf,.pptx,.docx,.txt,.md"
              multiple
              hidden
              onChange={(event) => {
                setRefs((list) => [...list, ...Array.from(event.target.files ?? [])]);
                event.target.value = "";
              }}
            />
            {refs.length ? (
              <ul className="flex flex-col gap-1">
                {refs.map((ref, index) => (
                  <li key={`${ref.name}-${index}`} className="flex items-center gap-2 rounded-lg p-1.5 hover:bg-muted/40">
                    <HugeiconsIcon icon={File02Icon} size={14} className="shrink-0 text-muted-foreground" />
                    <span className="min-w-0 flex-1 truncate text-xs">{ref.name}</span>
                    <button
                      type="button"
                      aria-label={`${ref.name} 빼기`}
                      onClick={() => setRefs((list) => list.filter((_, i) => i !== index))}
                      className="rounded-md p-1 text-muted-foreground hover:bg-muted hover:text-foreground"
                    >
                      <HugeiconsIcon icon={Cancel01Icon} size={12} />
                    </button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted-foreground">{GUIDE[kind].references}</p>
            )}
          </Panel>

          <Panel title="제목과 요청 · 선택" bodyClassName="flex flex-col gap-3">
            <Field label="제목" hint="비워 두면 파일 이름이나 첫 줄로 정합니다.">
              <Input value={title} onChange={(event) => setTitle(event.target.value)} placeholder={GUIDE[kind].title} />
            </Field>
            <Field label="덧붙일 요청">
              <Textarea
                rows={2}
                value={memo}
                onChange={(event) => setMemo(event.target.value)}
                placeholder={GUIDE[kind].memo}
              />
            </Field>
          </Panel>

          <Button onClick={start} disabled={busy} className="h-10">
            {busy ? <Spinner className="border-primary-foreground/30 border-t-primary-foreground" /> : <HugeiconsIcon icon={SparklesIcon} size={15} />}
            정리 시작
          </Button>
        </div>
      </div>
    </div>
  );
}
