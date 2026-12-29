import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { HugeiconsIcon } from "@hugeicons/react";
import { Download04Icon, FolderOpenIcon, LinkSquare02Icon, Upload04Icon } from "@hugeicons/core-free-icons";
import { Button } from "@/components/ui/button";
import { Select, Textarea } from "@/components/ui/field";
import { Notice, Working } from "@/components/ui/panel";
import { download, getJSON, usageLine, type Session, type Slot } from "@/lib/api";
import { useApp } from "@/lib/app";

function slotLabel(item: Slot): string {
  if (item.kind === "cell") return item.context || item.text || "표 칸";
  if (item.text) return item.text.length > 30 ? `${item.text.slice(0, 29)}…` : item.text;
  return item.context ? `"${item.context}" 아래 빈 줄` : "빈 줄";
}

/** 양식 파일에 정리본 내용을 직접 써서 완성된 파일을 돌려준다. */
export function FillTab({ session, onChange }: { session: Session; onChange: (session: Session) => void }) {
  const { toast, fail } = useApp();
  const [templates, setTemplates] = useState<{ name: string }[]>([]);
  const [picked, setPicked] = useState(session.template?.name ?? "");
  const [withTranscript, setWithTranscript] = useState(false);
  const [filling, setFilling] = useState(false);
  const [preview, setPreview] = useState<{ html: string; name: string } | null>(null);
  const [previewError, setPreviewError] = useState("");
  const [showAll, setShowAll] = useState(false);
  const [values, setValues] = useState<Record<string, string>>({});
  const fileInput = useRef<HTMLInputElement>(null);
  const saveTimer = useRef<number | null>(null);
  // 방금 이 화면이 저장한 내용. 서버 값이 이것과 같으면 입력 중인 칸을 덮어쓰지 않는다.
  const sentKey = useRef("");

  const fills = session.fills;
  const savedItems = useMemo(() => fills?.items ?? [], [fills]);
  const savedKey = JSON.stringify(savedItems);
  const written = savedItems.length > 0;
  const base = session.template?.items ?? [];
  const slots = [...base, ...(fills?.extra_items ?? [])];
  const shown = showAll ? slots : slots.filter((slot) => savedItems.some((item) => item.id === slot.id));

  const loadTemplates = useCallback(async () => {
    const list = await getJSON<{ name: string }[]>("/api/templates");
    setTemplates(list);
    setPicked((current) => current || list[0]?.name || "");
  }, []);
  useEffect(() => {
    loadTemplates().catch(fail);
  }, [loadTemplates, fail]);

  // 서버에 저장된 글이 바뀌면 고치는 칸과 미리 보기를 거기에 맞춘다.
  useEffect(() => {
    if (savedKey !== sentKey.current) setValues(Object.fromEntries(savedItems.map((item) => [item.id, item.text])));
    if (!savedItems.length) {
      setPreview(null);
      return;
    }
    let alive = true;
    getJSON<{ html: string; name: string }>(`/api/sessions/${session.id}/filled/preview`)
      .then((result) => {
        if (!alive) return;
        setPreview(result);
        setPreviewError("");
      })
      .catch((problem: Error) => alive && setPreviewError(problem.message));
    return () => {
      alive = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [savedKey, session.id]);

  async function chooseTemplate(name: string) {
    if (!name) return;
    try {
      onChange(await getJSON<Session>(`/api/sessions/${session.id}/template`, { json: { name } }));
      setPicked(name);
      setShowAll(false);
    } catch (problem) {
      fail(problem);
    }
  }

  async function upload(file: File | undefined) {
    if (!file) return;
    const form = new FormData();
    form.set("file", file);
    try {
      const uploaded = await getJSON<{ name: string }>("/api/templates", { method: "POST", body: form });
      await loadTemplates();
      await chooseTemplate(uploaded.name);
    } catch (problem) {
      fail(problem);
    }
  }

  async function fill() {
    if (fills && !window.confirm("양식 파일을 처음부터 다시 쓸까요? 지금 고쳐 둔 글은 새 것으로 바뀝니다.")) return;
    setFilling(true);
    try {
      onChange(await getJSON<Session>(`/api/sessions/${session.id}/fill`, { json: { with_transcript: withTranscript } }));
    } catch (problem) {
      fail(problem);
    }
    setFilling(false);
  }

  /** 고친 글을 서버에 저장한다. */
  const saveValues = useCallback(
    async (next: Record<string, string>) => {
      if (saveTimer.current) window.clearTimeout(saveTimer.current);
      saveTimer.current = null;
      const items = Object.entries(next)
        .filter(([, text]) => text.trim())
        .map(([id, text]) => ({ id, text }));
      if (JSON.stringify(items) === savedKey) return;
      sentKey.current = JSON.stringify(items);
      try {
        onChange(await getJSON<Session>(`/api/sessions/${session.id}/fills`, { method: "PUT", json: { items } }));
      } catch (problem) {
        fail(problem);
      }
    },
    [savedKey, session.id, onChange, fail],
  );

  function edit(id: string, text: string) {
    const next = { ...values, [id]: text };
    setValues(next);
    if (saveTimer.current) window.clearTimeout(saveTimer.current);
    saveTimer.current = window.setTimeout(() => void saveValues(next), 700);
  }

  async function fileAction(run: () => Promise<void>) {
    try {
      await saveValues(values);
      await run();
    } catch (problem) {
      fail(problem);
    }
  }

  if (!session.summary) {
    return <p className="py-12 text-center text-sm text-muted-foreground">정리본을 먼저 만들면 양식 파일에 쓸 수 있습니다.</p>;
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-2">
        <Select
          value={picked}
          onChange={(event) => setPicked(event.target.value)}
          disabled={!templates.length}
          aria-label="양식 고르기"
          className="min-w-44 flex-1"
        >
          {templates.length ? (
            templates.map((template) => <option key={template.name}>{template.name}</option>)
          ) : (
            <option value="">올린 양식이 없습니다</option>
          )}
        </Select>
        <Button variant="outline" onClick={() => chooseTemplate(picked)} disabled={!picked || picked === session.template?.name}>
          이 양식 쓰기
        </Button>
        <Button variant="outline" onClick={() => fileInput.current?.click()}>
          <HugeiconsIcon icon={Upload04Icon} size={14} />새 양식 올리기
        </Button>
        <input
          ref={fileInput}
          type="file"
          accept=".docx"
          hidden
          onChange={(event) => {
            void upload(event.target.files?.[0]);
            event.target.value = "";
          }}
        />
      </div>

      {session.template ? (
        <>
          <p className="text-xs text-muted-foreground">
            지금 양식: {session.template.name} · 글을 쓸 수 있는 자리 {base.length}곳
          </p>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={withTranscript}
              onChange={(event) => setWithTranscript(event.target.checked)}
              className="mt-1 h-4 w-4 accent-[var(--primary)]"
            />
            <span>
              전사본도 함께 보내기
              <span className="block text-xs text-muted-foreground">
                정리본에 없는 세부 내용까지 쓸 수 있지만 토큰이 더 듭니다.
              </span>
            </span>
          </label>
          <div className="flex flex-wrap items-center gap-3">
            <Button variant={written ? "outline" : "default"} onClick={fill} disabled={filling}>
              {fills ? "처음부터 다시 쓰기" : "이 양식에 써서 파일 만들기"}
            </Button>
            {filling && <Working>Claude가 양식 파일에 쓸 글을 만들고 있습니다.</Working>}
          </div>
        </>
      ) : (
        <p className="rounded-xl border border-dashed border-border px-4 py-8 text-center text-sm text-muted-foreground">
          Word(.docx) 양식 파일을 올린 뒤 "이 양식 쓰기"를 누르세요.
          <br />
          정리본 내용을 그 파일에 직접 써서 완성된 파일로 돌려드립니다. 원본 양식 파일은 그대로 남습니다.
        </p>
      )}

      {written && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/20 bg-primary/[0.04] px-4 py-3">
            <div className="flex min-w-0 flex-col">
              <strong className="text-sm font-semibold">완성된 파일</strong>
              <span className="text-xs break-all text-muted-foreground">{preview?.name}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                onClick={() =>
                  fileAction(async () => {
                    const { name } = await getJSON<{ name: string }>(`/api/sessions/${session.id}/filled/open`, {
                      json: { reveal: false },
                    });
                    toast(`${name} 파일을 열었습니다.`);
                  })
                }
              >
                <HugeiconsIcon icon={LinkSquare02Icon} size={14} />
                파일 열기
              </Button>
              <Button
                variant="outline"
                onClick={() =>
                  fileAction(async () => toast(`${await download(`/api/sessions/${session.id}/filled`)} 파일을 저장했습니다.`))
                }
              >
                <HugeiconsIcon icon={Download04Icon} size={14} />
                내려받기
              </Button>
              <Button
                variant="ghost"
                onClick={() =>
                  fileAction(async () => {
                    await getJSON(`/api/sessions/${session.id}/filled/open`, { json: { reveal: true } });
                  })
                }
              >
                <HugeiconsIcon icon={FolderOpenIcon} size={14} />
                폴더에서 보기
              </Button>
            </div>
          </div>
          <p className="text-xs text-muted-foreground tabular-nums">{usageLine(fills)}</p>
        </>
      )}
      {fills && !written && <Notice>양식에 쓸 내용을 찾지 못했습니다. 아래에서 직접 써넣거나 다시 시도해 주세요.</Notice>}

      {fills?.notes?.length ? (
        <div>
          <h5 className="mb-1 text-sm font-semibold">직접 확인할 것</h5>
          <ul className="list-disc space-y-0.5 pl-5 text-sm">
            {fills.notes.map((note, index) => (
              <li key={index}>{note}</li>
            ))}
          </ul>
        </div>
      ) : null}

      {written && (
        <div>
          <h5 className="mb-1.5 flex items-center gap-2 text-sm font-semibold">
            완성된 문서 미리 보기
            <span className="flex items-center gap-1 text-xs font-normal text-muted-foreground">
              <i className="inline-block h-3 w-3 rounded-sm border border-amber-300 bg-mark" />
              앱이 써넣은 곳
            </span>
          </h5>
          {previewError ? (
            <Notice>{previewError}</Notice>
          ) : preview ? (
            <div
              className="doc overflow-x-auto rounded-lg border border-border bg-white px-8 py-7 shadow-sm"
              dangerouslySetInnerHTML={{ __html: preview.html }}
            />
          ) : (
            <Working>문서를 불러오고 있습니다.</Working>
          )}
        </div>
      )}

      {fills && (
        <details className="rounded-xl border border-border/60 bg-background/50" open={!written || undefined}>
          <summary className="cursor-pointer px-3 py-2 text-sm font-semibold select-none">써넣은 글 고치기</summary>
          <div className="border-t border-border/60 p-3">
            <p className="mb-2 text-xs text-muted-foreground">
              여기서 고치면 미리 보기와 완성된 파일에 바로 반영됩니다.{" "}
              <button
                type="button"
                className="text-foreground underline underline-offset-2"
                onClick={async () => {
                  await saveValues(values);
                  setShowAll((value) => !value);
                }}
              >
                {showAll ? "써넣은 자리만 보기" : `양식의 모든 자리 보기(${slots.length})`}
              </button>
            </p>
            {shown.length ? (
              <ul className="flex flex-col">
                {shown.map((slot) => (
                  <li key={slot.id} className="grid gap-x-3 gap-y-1 border-t border-border/50 py-2.5 first:border-t-0 sm:grid-cols-[13rem_1fr]">
                    <div className="min-w-0">
                      <span className="block text-sm font-medium break-keep">{slotLabel(slot)}</span>
                      <span className="block text-xs text-muted-foreground">
                        {slot.id}
                        {slot.added && " · 새로 덧붙이는 행"}
                      </span>
                      {slot.text && slot.kind === "cell" && slot.context && (
                        <span className="block text-xs text-muted-foreground">원래 글: {slot.text}</span>
                      )}
                    </div>
                    <Textarea
                      rows={1}
                      value={values[slot.id] ?? ""}
                      onChange={(event) => edit(slot.id, event.target.value)}
                      aria-label={`${slotLabel(slot)}에 넣을 글`}
                      className="min-h-9 [field-sizing:content]"
                    />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-muted-foreground">
                써넣은 자리가 없습니다. "양식의 모든 자리 보기"를 눌러 직접 써넣을 수 있습니다.
              </p>
            )}
          </div>
        </details>
      )}
    </div>
  );
}
