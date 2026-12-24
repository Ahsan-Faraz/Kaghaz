"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import type { Source } from "@/lib/api/client";

import { place } from "./highlight";
import { PdfPage } from "./lazy-pdf-page";

/** The printed page behind a citation. Give it a `key` per source so it starts at the first cited page. */
export function SourcePanel({ source, onClose }: { source: Source; onClose: () => void }) {
  const [page, setPage] = useState(source.page_start);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    // On a phone the panel is below the answer; beside it on a wide screen.
    if (!matchMedia("(min-width: 64rem)").matches)
      panel.current?.scrollIntoView({ block: "start" });
  }, []);
  return (
    <section
      ref={panel}
      aria-label={`Source ${source.number}`}
      className="bg-carbon text-paper flex flex-col p-4 sm:p-6 lg:sticky lg:top-0 lg:h-dvh"
    >
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1">
          <h2 className="text-xl">{place(source.text)}</h2>
          <p className="mt-1 text-sm">
            {source.document_title}, page {page}
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="border-paper min-h-11 shrink-0 rounded-full border-2 px-4 font-bold"
        >
          Close
        </button>
      </div>
      {/* The gutter stays reserved: a scrollbar that comes and goes changes the width, and every new width redraws the page. */}
      <div className="mt-4 max-h-[75dvh] min-h-0 flex-1 [scrollbar-gutter:stable] overflow-y-auto lg:max-h-none">
        <PdfPage documentId={source.document_id} page={page} boxes={source.line_boxes} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-6">
        {source.page_end > source.page_start && (
          <button
            type="button"
            className="min-h-11 underline underline-offset-4"
            onClick={() => setPage(page < source.page_end ? page + 1 : source.page_start)}
          >
            {page < source.page_end ? "Next cited page" : "First cited page"}
          </button>
        )}
        <Link
          href={`/library/${source.document_id}?page=${page}`}
          className="flex min-h-11 items-center underline underline-offset-4"
        >
          Open in the law library
        </Link>
      </div>
    </section>
  );
}
