"use client";

import { useEffect, useRef, useState } from "react";

type Props = { heading: string; secret: string; children: React.ReactNode; onDone: () => void };

/** A password or key right after it was made. It is kept in this tab's memory only. */
export function ShownOnce({ heading, secret, children, onDone }: Props) {
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => title.current?.focus(), []);
  return (
    <section
      aria-labelledby="shown-once"
      className="sheet border-ribbon mt-8 border-s-4 px-5 py-6 sm:px-8"
    >
      <h2 id="shown-once" ref={title} tabIndex={-1} className="text-2xl outline-none">
        {heading}
      </h2>
      <div className="mt-3 max-w-2xl">{children}</div>
      <p className="bg-marker mt-4 inline-block px-2 py-1 text-xl font-bold break-all select-all">
        {secret}
      </p>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() =>
            navigator.clipboard.writeText(secret).then(
              () => setCopied("yes"),
              () => setCopied("no"),
            )
          }
          className="bg-carbon text-paper min-h-11 rounded-full px-6 font-bold"
        >
          Copy
        </button>
        <button
          type="button"
          onClick={onDone}
          className="border-ink min-h-11 rounded-full border-2 px-6 font-bold"
        >
          I&apos;ve saved it
        </button>
        <p role="status">
          {copied === "yes" && "Copied."}
          {copied === "no" && "Your browser didn't allow it. Select the text and copy it yourself."}
        </p>
      </div>
    </section>
  );
}
