"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { addNotice } from "./queries";

/** Upload of one notice. */
export function AddNotice() {
  const cache = useQueryClient();
  const form = useRef<HTMLFormElement>(null);
  const add = useMutation({
    mutationFn: (data: FormData) => addNotice(data.get("file") as File, String(data.get("title"))),
    onSuccess: () => {
      form.current?.reset();
      return cache.invalidateQueries({ queryKey: ["notices", "uploads"] });
    },
  });
  return (
    <form
      ref={form}
      aria-label="Add a notice"
      onSubmit={(e) => {
        e.preventDefault();
        add.mutate(new FormData(e.currentTarget));
      }}
      className="sheet mt-8 grid gap-5 px-5 py-6 sm:grid-cols-2 sm:px-8"
    >
      <label className="font-bold">
        The notice, as a PDF
        <input
          type="file"
          name="file"
          accept="application/pdf"
          required
          className="file:border-ink mt-1 block min-h-11 w-full py-1 font-normal file:me-3 file:min-h-9 file:cursor-pointer file:rounded-full file:border-2 file:px-4 file:font-bold"
        />
      </label>
      <label className="font-bold">
        Name for your list (optional)
        <input
          name="title"
          maxLength={200}
          className="border-ink mt-1 block min-h-11 w-full border-b-2 bg-transparent font-normal"
        />
      </label>
      <p className="text-sm sm:col-span-2">
        Only your firm can open it. Kaghaz looks for names, CNICs and other personal details and
        hides them before the AI model reads the notice.
      </p>
      <button
        type="submit"
        disabled={add.isPending}
        className="bg-ribbon min-h-11 justify-self-start rounded-full px-8 font-bold text-white disabled:opacity-60"
      >
        {add.isPending ? "Uploading…" : "Add notice"}
      </button>
      {add.data === false && (
        <p role="status" className="sm:col-span-2">
          This file is already in your list.
        </p>
      )}
      {add.error && (
        <p role="alert" className="text-ribbon font-bold sm:col-span-2">
          {add.error.message}
        </p>
      )}
    </form>
  );
}
