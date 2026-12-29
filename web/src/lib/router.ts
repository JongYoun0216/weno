import { useMemo, useSyncExternalStore } from "react";

export type TabId = "new" | "records" | "calendar" | "settings";

export interface Route {
  tab: TabId;
  sessionId?: string;
  /** 화면마다 다른 값. 이 값이 바뀌면 내용이 전환된다. */
  key: string;
}

export function parseRoute(hash: string): Route {
  const record = hash.match(/^#\/s\/([\w-]+)$/);
  if (record) return { tab: "records", sessionId: record[1], key: `s:${record[1]}` };
  if (hash === "#/records") return { tab: "records", key: "records" };
  if (hash === "#/calendar") return { tab: "calendar", key: "calendar" };
  if (hash === "#/settings") return { tab: "settings", key: "settings" };
  return { tab: "new", key: "new" };
}

function subscribe(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

export function useRoute(): Route {
  const hash = useSyncExternalStore(subscribe, () => window.location.hash);
  return useMemo(() => parseRoute(hash), [hash]);
}

export function navigate(hash: string) {
  window.location.hash = hash;
}
