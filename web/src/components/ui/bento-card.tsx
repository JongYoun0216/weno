"use client";

// 앱 전체의 틀. 원본 bento-card에서 구조만 가져왔다: 왼쪽의 탭 목록(고른 탭으로 미끄러져 가는 표시),
// 오른쪽의 제목과 내용, 탭을 바꿀 때 흐려지며 바뀌는 전환.
// 원본의 꾸밈(겹친 카드, 점 세 개가 달린 창 틀, 위쪽 문구, 작은 글자)은 빼고 화면 전체를 채운다.

import React from "react";
import { motion, AnimatePresence, LayoutGroup } from "motion/react";
import { HugeiconsIcon } from "@hugeicons/react";
import { cn } from "@/lib/utils";

export interface BentoTab {
  id: string;
  label: string;
  icon: any;
  badge?: string;
  header: string;
  description: string;
}

interface BentoCardProps {
  brand: React.ReactNode;
  tabs: BentoTab[];
  activeId: string;
  onSelect: (id: string) => void;
  /** 비우면 고른 탭의 제목과 설명을 쓴다. */
  header?: string;
  description?: string;
  /** 화면이 제목을 직접 그릴 때 위쪽 제목을 숨긴다. */
  hideHeader?: boolean;
  /** 이 값이 바뀌면 내용이 전환 효과와 함께 바뀐다. */
  contentKey: string;
  sidebarFooter?: React.ReactNode;
  children: React.ReactNode;
}

const BentoCard = ({
  brand,
  tabs,
  activeId,
  onSelect,
  header,
  description,
  hideHeader,
  contentKey,
  sidebarFooter,
  children,
}: BentoCardProps) => {
  const activeTab = tabs.find((tab) => tab.id === activeId) ?? tabs[0];

  return (
    <div className="flex h-full w-full bg-background text-foreground antialiased">
      <nav
        aria-label="화면 고르기"
        className="flex w-16 shrink-0 flex-col gap-1 border-r border-border bg-muted/40 p-3 md:w-60"
      >
        <div className="mb-3 flex px-1 pt-2 pb-1 max-md:justify-center md:px-3">{brand}</div>
        <LayoutGroup>
          {tabs.map((tab) => {
            const isActive = activeTab.id === tab.id;
            const Icon = tab.icon;

            return (
              <button
                key={tab.id}
                onClick={() => onSelect(tab.id)}
                aria-current={isActive ? "page" : undefined}
                title={tab.label}
                className={cn(
                  "relative flex cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-base transition-colors max-md:justify-center",
                  isActive ? "text-foreground" : "text-muted-foreground hover:text-foreground",
                )}
              >
                <HugeiconsIcon icon={Icon} size={20} className="relative z-20 shrink-0" />
                <span className="relative z-20 hidden truncate font-medium md:inline">{tab.label}</span>
                {tab.badge && (
                  <span
                    className={cn(
                      "relative z-20 ml-auto hidden rounded-md px-1.5 py-0.5 text-xs leading-none tabular-nums transition-all md:inline",
                      isActive
                        ? "border border-primary/20 bg-primary/10 text-primary"
                        : "border border-transparent bg-muted text-muted-foreground",
                    )}
                  >
                    {tab.badge}
                  </span>
                )}

                {isActive && (
                  <motion.div
                    layoutId="sidebar-pill"
                    className="absolute left-0 z-30 h-5 w-[3px] rounded-full bg-primary"
                    transition={{ type: "spring", bounce: 0.2, duration: 0.6 }}
                  />
                )}
                {isActive && (
                  <motion.div
                    layoutId="backgroundIndicator"
                    className="absolute inset-0 rounded-xl border border-border/60 bg-background shadow-xs"
                    transition={{ type: "spring", bounce: 0.2, duration: 0.6 }}
                  />
                )}
              </button>
            );
          })}
        </LayoutGroup>
        {sidebarFooter && <div className="mt-auto">{sidebarFooter}</div>}
      </nav>

      <main className="relative flex min-w-0 flex-1 flex-col gap-5 overflow-hidden p-5 sm:p-8">
        {!hideHeader && (
          <header className="flex flex-col gap-1">
            <h1 className="line-clamp-1 text-2xl font-semibold tracking-tight text-foreground">
              {header ?? activeTab.header}
            </h1>
            <p className="line-clamp-1 text-sm text-muted-foreground">{description ?? activeTab.description}</p>
          </header>
        )}

        <AnimatePresence mode="popLayout" initial={false}>
          <motion.div
            key={contentKey}
            initial={{ opacity: 0, y: 8, filter: "blur(4px)" }}
            animate={{ opacity: 1, y: 0, filter: "blur(0px)" }}
            exit={{ opacity: 0, y: -8, filter: "blur(4px)" }}
            transition={{ duration: 0.3, ease: [0.23, 1, 0.32, 1] }}
            className="min-h-0 flex-1"
          >
            {children}
          </motion.div>
        </AnimatePresence>
      </main>
    </div>
  );
};

export default BentoCard;
