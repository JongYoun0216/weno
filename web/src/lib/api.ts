// 파이썬 서버(app/main.py)와 주고받는 모양과 호출 함수.

export type Kind = "lecture" | "meeting";

export interface Usage {
  input_tokens: number;
  output_tokens: number;
  cache_read_input_tokens: number;
  cache_creation_input_tokens: number;
}

export interface Utterance {
  speaker: string | null;
  start: number | null;
  text: string;
}

export interface Summary {
  markdown: string;
  model: string;
  usage: Usage;
  warning?: string | null;
  created_at: string;
}

export interface Slot {
  id: string;
  kind: "paragraph" | "cell";
  text: string;
  context: string;
  added?: boolean;
}

export interface Fills {
  items: { id: string; text: string }[];
  notes: string[];
  extra_items?: Slot[];
  model?: string;
  usage?: Usage;
}

export interface Session {
  id: string;
  title: string;
  kind: Kind;
  memo: string;
  created_at: string;
  transcript: {
    source_name: string;
    preamble: string;
    compact: string;
    utterances: Utterance[];
    stats: { raw_chars: number; compact_chars: number; utterances: number; speakers: string[]; duration_sec: number | null };
  };
  references: { name: string; chars: number }[];
  summary: Summary | null;
  template: { name: string; items: Slot[] } | null;
  fills: Fills | null;
  busy: boolean;
  /** 정리 한 번에 들 입력 토큰 어림값 */
  estimated_input: number;
}

export interface SessionMeta {
  id: string;
  title: string;
  kind: Kind;
  created_at: string;
  has_summary: boolean;
  template: string | null;
  duration_sec: number | null;
}

export interface Settings {
  model: string;
  effort: string;
  models: string[];
  caps: { effort: boolean; format: boolean };
  efforts: string[];
  has_key: boolean;
  key_hint: string;
  env_path: string;
  base_url: string;
}

export interface CheckReport {
  models: string[];
  model: string;
  model_changed: boolean;
  wanted_model: string;
  reply: string;
  caps: { effort: boolean; format: boolean };
}

export interface CalendarEvent {
  id: string;
  title: string;
  date: string; // 2026-12-29
  time: string; // 16:00 또는 빈 글
  note: string;
  session_id?: string;
  session_title?: string;
  created_at: string;
}

export interface Candidate {
  /** event: 정리본의 일정 표에서 온 것. action: 액션 아이템 표의 마감일에서 온 것. */
  kind: "event" | "action";
  title: string;
  date: string;
  time: string;
  note: string;
  key: string;
  saved: boolean;
}

type Init = RequestInit & { json?: unknown };

export async function api(path: string, init: Init = {}): Promise<Response> {
  const { json, ...rest } = init;
  const request: RequestInit = { ...rest };
  if (json !== undefined) {
    request.method ??= "POST";
    request.headers = { "Content-Type": "application/json" };
    request.body = JSON.stringify(json);
  }
  let response: Response;
  try {
    response = await fetch(path, request);
  } catch {
    throw new Error("앱 서버에 연결하지 못했습니다. 앱이 켜져 있는지 확인해 주세요.");
  }
  if (!response.ok) {
    let detail = `오류가 났습니다(${response.status}).`;
    try {
      const body = await response.json();
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // 본문이 JSON이 아니면 위의 기본 문구를 쓴다
    }
    throw new Error(detail);
  }
  return response;
}

export async function getJSON<T>(path: string, init?: Init): Promise<T> {
  return (await api(path, init)).json() as Promise<T>;
}

/** 서버가 주는 파일을 내려받고 파일 이름을 돌려준다. */
export async function download(path: string): Promise<string> {
  const response = await api(path);
  const header = response.headers.get("content-disposition") || "";
  const encoded = header.match(/filename\*=utf-8''([^;]+)/i);
  const plain = header.match(/filename="?([^";]+)"?/i);
  const name = encoded ? decodeURIComponent(encoded[1]) : plain ? plain[1] : "download";
  const url = URL.createObjectURL(await response.blob());
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
  return name;
}

export const KIND: Record<Kind, string> = { lecture: "수업", meeting: "회의" };
export const EFFORT: Record<string, string> = { low: "가볍게", medium: "보통", high: "깊게" };

export function duration(seconds: number | null): string | null {
  if (seconds == null) return null;
  const minutes = Math.max(1, Math.round(seconds / 60));
  return minutes >= 60 ? `${Math.floor(minutes / 60)}시간 ${minutes % 60}분` : `${minutes}분`;
}

export function clock(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = String(seconds % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${String(m).padStart(2, "0")}:${s}`;
}

export function when(iso: string): string {
  const d = new Date(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일 ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

export function usageLine(block: { model?: string; usage?: Usage } | null | undefined): string {
  if (!block?.usage) return "";
  const u = block.usage;
  const input = u.input_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens;
  return `${block.model ?? ""} · 입력 ${input.toLocaleString()} 토큰 · 출력 ${u.output_tokens.toLocaleString()} 토큰`;
}

// ---------- 날짜 ----------

export function isoDate(date: Date): string {
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

export function fromIso(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

const WEEKDAYS = ["일", "월", "화", "수", "목", "금", "토"];

export function longDate(iso: string): string {
  const d = fromIso(iso);
  return `${d.getMonth() + 1}월 ${d.getDate()}일 (${WEEKDAYS[d.getDay()]})`;
}

export { WEEKDAYS };
