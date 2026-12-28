"use client";

import { useMutation } from "@tanstack/react-query";

import { DraftLetter } from "./draft-letter";
import { draftReply } from "./queries";

/** Asks for a draft reply; it is only made when the button is pressed. */
export function DraftReply({ id }: { id: string }) {
  const draft = useMutation({ mutationFn: () => draftReply(id) });
  if (!draft.data)
    return (
      <section aria-label="Draft reply" className="mt-8">
        <button
          type="button"
          disabled={draft.isPending}
          onClick={() => draft.mutate()}
          className="bg-ribbon min-h-12 rounded-full px-8 font-bold text-white disabled:opacity-60"
        >
          {draft.isPending ? "Writing…" : "Draft a reply"}
        </button>
        <p className="mt-2 text-sm">
          You get a letter with blanks to fill in. Kaghaz never sends anything.
        </p>
        {draft.error && (
          <p role="alert" className="text-ribbon mt-3 font-bold">
            {draft.error.message}
          </p>
        )}
      </section>
    );
  return <DraftLetter draft={draft.data} />;
}
