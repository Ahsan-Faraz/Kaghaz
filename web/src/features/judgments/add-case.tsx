"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";

import type { LawDocument } from "@/lib/api/client";

import { addCaseFile, isWaiting, ownFilesQuery } from "./queries";

/** Upload of a firm's own case file, and the files that can't be searched yet. */
export function AddCase() {
  const cache = useQueryClient();
  const form = useRef<HTMLFormElement>(null);
  const { data: files = [] } = useQuery(ownFilesQuery);
  const waiting = files.filter(isWaiting).length;
  useEffect(() => {
    // A file that has just been read belongs in the results.
    void cache.invalidateQueries({ queryKey: ["judgments", "found"] });
  }, [waiting, cache]);
  const add = useMutation({
    mutationFn: (data: FormData) =>
      addCaseFile(data.get("file") as File, String(data.get("title"))),
    onSuccess: () => {
      form.current?.reset();
      return cache.invalidateQueries({ queryKey: ["judgments", "files"] });
    },
  });
  return (
    <details className="mt-6" open={files.length > 0 || undefined}>
      <summary className="flex min-h-11 cursor-pointer items-center font-bold underline underline-offset-4">
        Add a case file of your own
      </summary>
      <div className="sheet mt-2 max-w-3xl px-5 py-6 sm:px-8">
        <p>
          Only your firm can find or open it. Names, CNICs and other personal details are hidden
          before any AI model reads it.
        </p>
        <form
          ref={form}
          onSubmit={(e) => {
            e.preventDefault();
            add.mutate(new FormData(e.currentTarget));
          }}
          className="mt-5 grid gap-5 sm:grid-cols-2"
        >
          <label className="font-bold">
            PDF file
            <input
              type="file"
              name="file"
              accept="application/pdf"
              required
              className="file:border-ink mt-1 block min-h-11 w-full py-1 font-normal file:me-3 file:min-h-9 file:cursor-pointer file:rounded-full file:border-2 file:px-4 file:font-bold"
            />
          </label>
          <label className="font-bold">
            Name of the case (optional)
            <input
              name="title"
              maxLength={200}
              className="border-ink mt-1 block min-h-11 w-full border-b-2 bg-transparent font-normal"
            />
          </label>
          <button
            type="submit"
            disabled={add.isPending}
            className="bg-carbon text-paper min-h-11 justify-self-start rounded-full px-6 font-bold disabled:opacity-60"
          >
            {add.isPending ? "Uploading…" : "Add case file"}
          </button>
        </form>
        {add.error && (
          <p role="alert" className="text-ribbon mt-4 font-bold">
            {add.error.message}
          </p>
        )}
        {files.length > 0 && (
          <ul aria-live="polite" className="border-ink/20 mt-6 grid gap-2 border-t pt-4">
            {files.map((file) => (
              <li key={file.id}>
                <span className="font-bold">{file.title}</span>: {progress(file)}
              </li>
            ))}
          </ul>
        )}
      </div>
    </details>
  );
}

function progress(file: LawDocument): string {
  if (file.status === "quarantined")
    return "held, because it seems to contain instructions for the AI. Your admin must look at it.";
  if (file.error_code === "rejected_by_admin") return "rejected by your admin, so it's never read.";
  if (file.status === "failed") return "could not be read.";
  if (file.status === "ready") return "making it searchable…";
  if (file.pages_processed > 0)
    return `reading page ${file.pages_processed} of ${file.page_count}…`;
  return "waiting to be read…";
}
