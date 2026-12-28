"use client";

import { useEffect, useRef, type ReactNode } from "react";

type Props = {
  label: string;
  heading: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
  footer?: ReactNode;
};

/** The evidence for a statement: beside it on a wide screen, below it on a phone. */
export function SidePanel({ label, heading, subtitle, onClose, children, footer }: Props) {
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!matchMedia("(min-width: 64rem)").matches)
      panel.current?.scrollIntoView({ block: "start" });
  }, []);
  return (
    <section
      ref={panel}
      aria-label={label}
      className="bg-carbon text-paper flex flex-col p-4 sm:p-6 lg:sticky lg:top-0 lg:h-dvh"
    >
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1">
          <h2 className="text-xl">{heading}</h2>
          {subtitle && <p className="mt-1 text-sm">{subtitle}</p>}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="border-paper min-h-11 shrink-0 rounded-full border-2 px-4 font-bold"
        >
          Close
        </button>
      </div>
      {/* The gutter stays reserved: a scrollbar that comes and goes changes the width, and every new width redraws the page. */}
      <div className="mt-4 max-h-[75dvh] min-h-0 flex-1 [scrollbar-gutter:stable] overflow-y-auto lg:max-h-none">
        {children}
      </div>
      {footer}
    </section>
  );
}
