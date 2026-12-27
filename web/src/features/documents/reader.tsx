"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PdfPage } from "@/features/citations/lazy-pdf-page";

import { documentQuery } from "./queries";

const SHELVES: Record<string, [href: string, name: string]> = {
  judgment: ["/judgments", "Court judgments"],
  notice: ["/notices", "Notices"],
};

/** Reads one stored PDF page by page. */
export function Reader({ id, startPage }: { id: string; startPage: number }) {
  const { data, error } = useQuery(documentQuery(id));
  const [page, setPage] = useState(startPage);
  if (error)
    return (
      <p role="alert" className="gutter text-ribbon py-16 font-bold">
        {error.message}
      </p>
    );
  const [shelf, name] = SHELVES[data?.kind ?? ""] ?? ["/library", "Law library"];
  const last = data?.page_count ?? page;
  const go = (to: number) => setPage(Math.min(Math.max(1, to), last));
  const button = "border-ink min-h-11 rounded-full border-2 px-4 font-bold disabled:opacity-40";
  return (
    <div className="gutter mx-auto max-w-5xl pt-6 pb-20">
      <Link href={shelf} className="inline-flex min-h-11 items-center underline underline-offset-4">
        {name}
      </Link>
      <h1 className="text-3xl sm:text-4xl">{data?.title ?? "Opening…"}</h1>
      <div className="bg-desk sticky top-0 z-10 flex flex-wrap items-center gap-3 py-4">
        <button type="button" className={button} disabled={page <= 1} onClick={() => go(page - 1)}>
          Back
        </button>
        <form
          key={page}
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            go(Number(new FormData(e.currentTarget).get("page")) || page);
          }}
        >
          <label htmlFor="page">Page</label>
          <input
            id="page"
            name="page"
            inputMode="numeric"
            defaultValue={page}
            className="border-ink bg-paper min-h-11 w-16 border-b-2 text-center"
          />
          <span>of {last}</span>
        </form>
        <button
          type="button"
          className={button}
          disabled={page >= last}
          onClick={() => go(page + 1)}
        >
          Next
        </button>
      </div>
      <PdfPage documentId={id} page={page} />
    </div>
  );
}
