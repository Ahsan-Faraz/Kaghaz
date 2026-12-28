"use client";

import { useState } from "react";

import { Stamp } from "@/components/ui/stamp";

/** A drafted reply to finish by hand. Changes stay in this tab: Kaghaz neither saves nor sends it. */
export function DraftLetter({ draft }: { draft: string }) {
  const [text, setText] = useState(draft);
  const [copied, setCopied] = useState<"yes" | "no" | null>(null);
  const copy = () =>
    navigator.clipboard.writeText(text).then(
      () => setCopied("yes"),
      () => setCopied("no"),
    );
  return (
    <section aria-labelledby="draft" className="sheet mt-8 px-5 py-8 sm:px-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h2 id="draft" className="text-2xl">
          Your reply
        </h2>
        <Stamp>Draft</Stamp>
      </div>
      <p id="draft-help" className="mt-3 max-w-2xl">
        Fill in the blanks and the parts in [brackets], and have a tax advisor check it. Your
        changes aren&apos;t saved here, so copy the text before you leave.
      </p>
      <textarea
        aria-labelledby="draft"
        aria-describedby="draft-help"
        value={text}
        rows={24}
        spellCheck
        onChange={(e) => {
          setText(e.target.value);
          setCopied(null);
        }}
        className="border-ink/40 mt-5 block w-full border-2 bg-white p-4 leading-relaxed"
      />
      <div className="mt-4 flex flex-wrap items-center gap-4">
        <button
          type="button"
          onClick={copy}
          className="bg-carbon text-paper min-h-11 rounded-full px-6 font-bold"
        >
          Copy the text
        </button>
        <p role="status">
          {copied === "yes" && "Copied."}
          {copied === "no" && "Your browser didn't allow it. Select the text and copy it yourself."}
        </p>
      </div>
    </section>
  );
}
