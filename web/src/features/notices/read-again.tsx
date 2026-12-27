"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import type { Language, Notice } from "@/lib/api/client";

import { readAgain } from "./queries";
import { LANGUAGES } from "./words";

/** Reads the notice once more, for another language or after a failure. */
export function ReadAgain({ notice }: { notice: Notice }) {
  const cache = useQueryClient();
  const again = useMutation({
    mutationFn: (form: FormData) =>
      readAgain(notice.document_id, String(form.get("language")) as Language),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["notices"] }),
  });
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        again.mutate(new FormData(e.currentTarget));
      }}
      className="mt-10 flex flex-wrap items-end gap-4"
    >
      <label className="font-bold">
        Explain it in
        <select
          name="language"
          defaultValue={notice.language}
          className="border-ink bg-paper mt-1 block min-h-11 border-b-2 px-2 font-normal"
        >
          {Object.entries(LANGUAGES).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <button
        type="submit"
        disabled={again.isPending}
        className="border-ink min-h-11 rounded-full border-2 px-6 font-bold disabled:opacity-60"
      >
        Read the notice again
      </button>
      {again.error && (
        <p role="alert" className="text-ribbon w-full font-bold">
          {again.error.message}
        </p>
      )}
    </form>
  );
}
