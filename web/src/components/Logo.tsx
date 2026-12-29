// WENO 로고. 그림은 파비콘과 같은 파일을 쓴다.
import mark from "@/assets/weno-mark.svg";
import { cn } from "@/lib/utils";

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <img src={mark} alt="" className="size-9 shrink-0" />
      <span className="hidden text-xl font-extrabold tracking-[0.08em] md:inline">WENO</span>
      <span className="sr-only md:hidden">WENO</span>
    </span>
  );
}
