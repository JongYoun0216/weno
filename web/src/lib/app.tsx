// 화면들이 함께 쓰는 상태: 기록 목록, 설정, 달력 일정, 알림, 창 제목.
import * as React from "react";
import { AnimatePresence, motion } from "motion/react";
import { getJSON, type CalendarEvent, type SessionMeta, type Settings } from "@/lib/api";
import { cn } from "@/lib/utils";

export interface ShellInfo {
  header?: string;
  description?: string;
  /** 브라우저 탭에 보일 이름 */
  windowTitle?: string;
  /** 화면이 제목을 직접 그릴 때 */
  hideHeader?: boolean;
}

interface Toast {
  id: number;
  message: string;
  kind?: "error";
}

interface AppValue {
  sessions: SessionMeta[];
  refreshSessions: () => Promise<void>;
  settings: Settings | null;
  refreshSettings: () => Promise<void>;
  events: CalendarEvent[];
  refreshEvents: () => Promise<void>;
  toast: (message: string, kind?: "error") => void;
  fail: (error: unknown) => void;
  shells: Record<string, ShellInfo>;
  setShell: (key: string, info: ShellInfo) => void;
  /** 방금 만든 기록의 id. 그 기록 화면이 열리면 정리를 바로 시작한다. */
  pendingStart: React.RefObject<string | null>;
}

const AppContext = React.createContext<AppValue | null>(null);

/** 지금 그려지는 화면의 key. 전환 중에 사라지는 화면은 예전 값을 그대로 갖는다. */
export const RouteKey = React.createContext("");

export function useApp(): AppValue {
  const value = React.useContext(AppContext);
  if (!value) throw new Error("AppProvider 밖에서 useApp을 불렀습니다.");
  return value;
}

/** 창 위쪽에 보일 제목과 설명을 화면이 정한다. */
export function useShell(info: ShellInfo) {
  const { setShell } = useApp();
  const key = React.useContext(RouteKey);
  const { header, description, windowTitle, hideHeader } = info;
  React.useEffect(() => {
    setShell(key, { header, description, windowTitle, hideHeader });
  }, [key, header, description, windowTitle, hideHeader, setShell]);
}

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [sessions, setSessions] = React.useState<SessionMeta[]>([]);
  const [settings, setSettings] = React.useState<Settings | null>(null);
  const [events, setEvents] = React.useState<CalendarEvent[]>([]);
  const [toasts, setToasts] = React.useState<Toast[]>([]);
  const [shells, setShells] = React.useState<Record<string, ShellInfo>>({});
  const pendingStart = React.useRef<string | null>(null);
  const nextToast = React.useRef(1);

  const toast = React.useCallback((message: string, kind?: "error") => {
    const id = nextToast.current++;
    setToasts((list) => [...list, { id, message, kind }]);
    window.setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), kind === "error" ? 7000 : 3500);
  }, []);
  const fail = React.useCallback(
    (error: unknown) => toast(error instanceof Error ? error.message : String(error), "error"),
    [toast],
  );

  const refreshSessions = React.useCallback(async () => setSessions(await getJSON<SessionMeta[]>("/api/sessions")), []);
  const refreshSettings = React.useCallback(async () => setSettings(await getJSON<Settings>("/api/settings")), []);
  const refreshEvents = React.useCallback(async () => setEvents(await getJSON<CalendarEvent[]>("/api/events")), []);
  const setShell = React.useCallback((key: string, info: ShellInfo) => {
    setShells((all) => {
      const old = all[key];
      if (
        old &&
        old.header === info.header &&
        old.description === info.description &&
        old.windowTitle === info.windowTitle &&
        old.hideHeader === info.hideHeader
      )
        return all;
      return { ...all, [key]: info };
    });
  }, []);

  React.useEffect(() => {
    Promise.all([refreshSessions(), refreshSettings(), refreshEvents()]).catch(fail);
  }, [refreshSessions, refreshSettings, refreshEvents, fail]);

  const value = React.useMemo<AppValue>(
    () => ({
      sessions,
      refreshSessions,
      settings,
      refreshSettings,
      events,
      refreshEvents,
      toast,
      fail,
      shells,
      setShell,
      pendingStart,
    }),
    [sessions, refreshSessions, settings, refreshSettings, events, refreshEvents, toast, fail, shells, setShell],
  );

  return (
    <AppContext.Provider value={value}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed bottom-6 left-1/2 z-[60] flex -translate-x-1/2 flex-col items-center gap-2"
      >
        <AnimatePresence>
          {toasts.map((item) => (
            <motion.div
              key={item.id}
              layout
              initial={{ opacity: 0, y: 10, filter: "blur(4px)" }}
              animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
              exit={{ opacity: 0, y: -6, filter: "blur(4px)" }}
              transition={{ duration: 0.25, ease: [0.23, 1, 0.32, 1] }}
              className={cn(
                "max-w-xl rounded-xl px-4 py-2.5 text-sm shadow-xl",
                item.kind === "error" ? "bg-destructive text-white" : "bg-foreground text-background",
              )}
            >
              {item.message}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </AppContext.Provider>
  );
}
