"use client";

import { useMutation } from "@tanstack/react-query";
import { useState } from "react";

const LOOK = "min-h-11 rounded-full border-2 px-5 font-bold disabled:opacity-60";

type Props = { label: string; question: string; yes: string; act: () => Promise<unknown> };

/** A button that asks a second time before it does something that is hard to take back. */
export function ConfirmButton({ label, question, yes, act }: Props) {
  const [asking, setAsking] = useState(false);
  const save = useMutation({ mutationFn: act, onSuccess: () => setAsking(false) });
  if (!asking)
    return (
      <button type="button" onClick={() => setAsking(true)} className={`${LOOK} border-ink`}>
        {label}
      </button>
    );
  return (
    <div role="group" aria-label={label}>
      <p className="font-bold">{question}</p>
      <div className="mt-3 flex flex-wrap gap-3">
        <button
          type="button"
          autoFocus
          disabled={save.isPending}
          onClick={() => save.mutate()}
          className={`${LOOK} bg-carbon border-carbon text-paper`}
        >
          {save.isPending ? "Saving…" : yes}
        </button>
        <button
          type="button"
          disabled={save.isPending}
          onClick={() => {
            save.reset();
            setAsking(false);
          }}
          className={`${LOOK} border-ink`}
        >
          Go back
        </button>
      </div>
      {save.error && (
        <p role="alert" className="text-ribbon mt-3 font-bold">
          {save.error.message}
        </p>
      )}
    </div>
  );
}
