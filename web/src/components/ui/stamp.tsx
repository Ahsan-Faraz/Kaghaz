import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/** A rubber stamp. */
export function Stamp({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <span
      className={cn(
        "border-ribbon text-ribbon font-display inline-block -rotate-3 rounded-md border-[3px] px-3 py-1.5 text-lg leading-tight",
        className,
      )}
    >
      {children}
    </span>
  );
}
