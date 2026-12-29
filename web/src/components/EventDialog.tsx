import { useEffect, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { Field, Input, Textarea } from "@/components/ui/field";
import { getJSON, isoDate } from "@/lib/api";
import { useApp } from "@/lib/app";

export interface EventDraft {
  /** 있으면 그 일정을 고치고, 없으면 새로 만든다. */
  id?: string;
  title?: string;
  date?: string;
  time?: string;
  note?: string;
  /** 이 일정이 나온 정리 기록 */
  session_id?: string;
}

/** 일정을 직접 넣거나 고치는 창. `draft`가 null이면 닫혀 있다. */
export function EventDialog({
  draft,
  onClose,
  onSaved,
}: {
  draft: EventDraft | null;
  onClose: () => void;
  onSaved?: (date: string) => void;
}) {
  const { refreshEvents, toast } = useApp();
  const [form, setForm] = useState({ title: "", date: "", time: "", note: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!draft) return;
    setForm({
      title: draft.title ?? "",
      date: draft.date ?? isoDate(new Date()),
      time: draft.time ?? "",
      note: draft.note ?? "",
    });
    setError("");
  }, [draft]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft) return;
    setBusy(true);
    setError("");
    try {
      if (draft.id) await getJSON(`/api/events/${draft.id}`, { method: "PUT", json: form });
      else await getJSON("/api/events", { json: { ...form, session_id: draft.session_id } });
      await refreshEvents();
      toast(draft.id ? "일정을 고쳤습니다." : "달력에 일정을 넣었습니다.");
      onSaved?.(form.date);
      onClose();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem));
    }
    setBusy(false);
  }

  return (
    <Dialog open={draft !== null} onClose={onClose} title={draft?.id ? "일정 고치기" : "일정 추가"}>
      <form onSubmit={submit} className="flex flex-col gap-4" noValidate>
        <Field label="일정 이름">
          <Input
            value={form.title}
            maxLength={200}
            aria-describedby="event-error"
            onChange={(event) => {
              setForm((f) => ({ ...f, title: event.target.value }));
              setError("");
            }}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="날짜">
            <Input
              type="date"
              value={form.date}
              aria-describedby="event-error"
              onChange={(event) => {
                setForm((f) => ({ ...f, date: event.target.value }));
                setError("");
              }}
            />
          </Field>
          <Field label="시간" optional>
            <Input type="time" value={form.time} onChange={(event) => setForm((f) => ({ ...f, time: event.target.value }))} />
          </Field>
        </div>
        <Field label="메모" optional>
          <Textarea rows={3} value={form.note} onChange={(event) => setForm((f) => ({ ...f, note: event.target.value }))} />
        </Field>
        <p id="event-error" aria-live="polite" className="min-h-4 text-xs text-destructive">
          {error}
        </p>
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={onClose}>
            취소
          </Button>
          <Button type="submit" disabled={busy}>
            {draft?.id ? "고친 내용 저장" : "달력에 넣기"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
