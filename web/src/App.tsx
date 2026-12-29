import { useEffect } from "react";
import { MotionConfig } from "motion/react";
import { Add01Icon, Calendar03Icon, Folder02Icon, Settings02Icon } from "@hugeicons/core-free-icons";
import { Logo } from "@/components/Logo";
import BentoCard, { type BentoTab } from "@/components/ui/bento-card";
import { isoDate } from "@/lib/api";
import { AppProvider, RouteKey, useApp } from "@/lib/app";
import { navigate, useRoute } from "@/lib/router";
import { cn } from "@/lib/utils";
import { CalendarView } from "@/screens/CalendarView";
import { NewRecord } from "@/screens/NewRecord";
import { RecordView } from "@/screens/RecordView";
import { Records } from "@/screens/Records";
import { SettingsView } from "@/screens/SettingsView";

function Shell() {
  const route = useRoute();
  const { sessions, settings, events, shells } = useApp();
  const today = isoDate(new Date());
  const upcoming = events.filter((event) => event.date >= today).length;

  const tabs: BentoTab[] = [
    {
      id: "new",
      label: "새 정리",
      icon: Add01Icon,
      header: "새 정리",
      description: "클로바노트로 받아쓴 글을 넣어 정리를 시작합니다.",
    },
    {
      id: "records",
      label: "기록",
      icon: Folder02Icon,
      badge: sessions.length ? String(sessions.length) : undefined,
      header: "지난 기록",
      description: "정리한 수업과 회의를 다시 엽니다.",
    },
    {
      id: "calendar",
      label: "달력",
      icon: Calendar03Icon,
      badge: upcoming ? String(upcoming) : undefined,
      header: "달력",
      description: "회의에서 확인한 일정과 직접 넣은 일정입니다.",
    },
    {
      id: "settings",
      label: "설정",
      icon: Settings02Icon,
      header: "설정",
      description: "Timely 연결과 정리에 쓸 모델을 정합니다.",
    },
  ];

  const info = shells[route.key] ?? {};
  useEffect(() => {
    document.title = info.windowTitle ? `${info.windowTitle} · WENO` : "WENO";
  }, [info.windowTitle]);
  const screen = route.sessionId ? (
    <RecordView id={route.sessionId} />
  ) : route.tab === "records" ? (
    <Records />
  ) : route.tab === "calendar" ? (
    <CalendarView />
  ) : route.tab === "settings" ? (
    <SettingsView />
  ) : (
    <NewRecord />
  );

  return (
    <BentoCard
      brand={<Logo />}
      tabs={tabs}
      activeId={route.tab}
      onSelect={(id) => navigate(`#/${id}`)}
      header={info.header}
      description={info.description}
      hideHeader={info.hideHeader}
      contentKey={route.key}
      sidebarFooter={
        <a
          href="#/settings"
          title={settings?.has_key ? `연결됨 · ${settings.model}` : "연동 키 없음"}
          className="flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm text-muted-foreground transition-colors hover:text-foreground max-md:justify-center"
        >
          <span
            className={cn(
              "h-2 w-2 shrink-0 rounded-full",
              settings == null ? "bg-border" : settings.has_key ? "bg-emerald-500" : "bg-destructive",
            )}
          />
          <span className="hidden truncate md:inline">
            {settings == null ? "확인 중" : settings.has_key ? settings.model : "연동 키 없음"}
          </span>
        </a>
      }
    >
      <RouteKey.Provider value={route.key}>{screen}</RouteKey.Provider>
    </BentoCard>
  );
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AppProvider>
        <Shell />
      </AppProvider>
    </MotionConfig>
  );
}
