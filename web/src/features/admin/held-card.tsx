"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import type { HeldFile } from "@/lib/api/client";
import { dayOf, textLanguage } from "@/lib/text";

import { decide, type Choice } from "./queries";
import { reason } from "./words";

type Props = {
  file: HeldFile;
  onOpen: (page: number) => void;
  onDecided: (choice: Choice) => void;
};

const ASK: Record<Choice, { question: string; yes: string }> = {
  release: {
    question: "Let Kaghaz read this file? You can't hold it again afterwards.",
    yes: "Yes, release it",
  },
  reject: {
    question: "Reject this file? It will never be read, and you can't undo this.",
    yes: "Yes, reject it",
  },
};

/** One held file: what was found, and the admin's decision, which is final. */
export function HeldCard({ file, onOpen, onDecided }: Props) {
  const cache = useQueryClient();
  const [choice, setChoice] = useState<Choice | null>(null);
  const save = useMutation({
    mutationFn: (chosen: Choice) => decide(file.document_id, chosen),
    onSuccess: async (_, chosen) => {
      onDecided(chosen);
      await Promise.all(
        ["admin", "notices", "judgments"].map((key) =>
          cache.invalidateQueries({ queryKey: [key] }),
        ),
      );
    },
  });
  const choose = (next: Choice | null) => {
    save.reset();
    setChoice(next);
  };
  const button = "min-h-11 rounded-full border-2 px-6 font-bold disabled:opacity-60";
  return (
    <article className="sheet px-5 py-6 sm:px-8">
      <h2 className="text-2xl [overflow-wrap:anywhere]">{file.title}</h2>
      <p className="text-soft mt-2 text-sm">
        {file.kind === "judgment" ? "Case file" : "Notice"}, held on {dayOf(file.held_at)}
      </p>
      <ul aria-label="What was found" className="mt-5 grid gap-5">
        {file.findings.map((finding, i) => (
          <li key={i} className="border-ribbon border-s-4 ps-4">
            <p className="font-bold">{reason(finding.rule)}</p>
            <blockquote
              className="mt-1 [overflow-wrap:anywhere]"
              {...textLanguage(finding.excerpt)}
            >
              {finding.excerpt}
            </blockquote>
            <button
              type="button"
              onClick={() => onOpen(finding.page_no)}
              className="min-h-11 underline underline-offset-4"
            >
              See page {finding.page_no}
            </button>
          </li>
        ))}
      </ul>
      <div className="border-ink/20 mt-5 border-t pt-5">
        {choice ? (
          <div role="group" aria-label="Confirm your decision">
            <p className="font-bold">{ASK[choice].question}</p>
            <div className="mt-3 flex flex-wrap gap-3">
              <button
                type="button"
                autoFocus
                disabled={save.isPending}
                onClick={() => save.mutate(choice)}
                className={`${button} bg-carbon border-carbon text-paper`}
              >
                {save.isPending ? "Saving…" : ASK[choice].yes}
              </button>
              <button
                type="button"
                disabled={save.isPending}
                onClick={() => choose(null)}
                className={`${button} border-ink`}
              >
                Go back
              </button>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap gap-3">
            <button
              type="button"
              onClick={() => choose("release")}
              className={`${button} border-ink`}
            >
              It&apos;s harmless
            </button>
            <button
              type="button"
              onClick={() => choose("reject")}
              className={`${button} border-ribbon text-ribbon`}
            >
              Reject it
            </button>
          </div>
        )}
        {save.error && (
          <p role="alert" className="text-ribbon mt-3 font-bold">
            {save.error.message}
          </p>
        )}
      </div>
    </article>
  );
}
