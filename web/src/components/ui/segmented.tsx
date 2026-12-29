import { motion } from "motion/react";
import { cn } from "@/lib/utils";

/** 여러 개 중 하나를 고르는 단추 묶음. 고른 쪽으로 바탕이 미끄러져 간다. */
export function Segmented<T extends string>({
  id,
  value,
  onChange,
  options,
  label,
}: {
  /** 화면 안에서 겹치지 않는 이름. 움직이는 바탕을 구분하는 데 쓴다. */
  id: string;
  value: T;
  onChange: (value: T) => void;
  options: { value: T; label: string; badge?: string }[];
  label: string;
}) {
  return (
    <div role="tablist" aria-label={label} className="inline-flex rounded-lg border border-border/60 bg-muted/50 p-0.5">
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="tab"
            aria-selected={active}
            onClick={() => onChange(option.value)}
            className={cn(
              "relative flex items-center gap-1.5 rounded-md px-3.5 py-1.5 text-sm font-medium transition-colors",
              active ? "text-foreground" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {active && (
              <motion.span
                layoutId={`segmented-${id}`}
                className="absolute inset-0 rounded-md border border-border/60 bg-background shadow-sm"
                transition={{ type: "spring", bounce: 0.2, duration: 0.5 }}
              />
            )}
            <span className="relative z-10">{option.label}</span>
            {option.badge && (
              <span className="relative z-10 rounded-md border border-primary/20 bg-primary/10 px-1.5 py-0.5 text-xs leading-none text-primary tabular-nums">
                {option.badge}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
