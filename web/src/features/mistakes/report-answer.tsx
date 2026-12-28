"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useId, useState } from "react";

import { sendReport, type Reported } from "./queries";

/** "Wrong answer": saves the masked question, the answer and what it was based on for review. */
export function ReportAnswer({ what }: { what: Reported }) {
  const [open, setOpen] = useState(false);
  const [comment, setComment] = useState("");
  const id = useId();
  const cache = useQueryClient();
  const send = useMutation({
    mutationFn: () => sendReport(what, comment),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["reports"] }),
  });

  if (send.isSuccess)
    return (
      <p role="status" className="border-ink/20 mt-8 border-t pt-4 font-bold">
        Reported. It&apos;s now waiting for review.
      </p>
    );
  return (
    <div className="border-ink/20 mt-8 border-t pt-3">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={id}
        className="text-ribbon min-h-11 font-bold underline underline-offset-4"
        onClick={() => setOpen(!open)}
      >
        Wrong answer?
      </button>
      {open && (
        <form
          id={id}
          className="mt-2 grid justify-items-start gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            send.mutate();
          }}
        >
          <label htmlFor={`${id}-comment`}>
            What&apos;s wrong with it? You can leave this empty.
          </label>
          <textarea
            id={`${id}-comment`}
            dir="auto"
            rows={2}
            maxLength={1000}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            className="border-ink w-full border-b-2 bg-transparent text-lg"
          />
          <p className="text-soft text-sm">
            This saves your question, the answer{"run_id" in what && ", the steps"} and the law it
            used, for your firm&apos;s admin to check. ID, phone and account numbers are hidden
            first. Names you type aren&apos;t, so leave them out.
          </p>
          {send.error && (
            <p role="alert" className="text-ribbon font-bold">
              {send.error.message}
            </p>
          )}
          <button
            type="submit"
            disabled={send.isPending}
            className="bg-ribbon min-h-11 rounded-full px-6 font-bold text-white disabled:opacity-60"
          >
            {send.isPending ? "Sending…" : "Report answer"}
          </button>
        </form>
      )}
    </div>
  );
}
