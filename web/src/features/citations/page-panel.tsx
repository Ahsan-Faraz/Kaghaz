"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import type { Source } from "@/lib/api/client";

import { PdfPage } from "./lazy-pdf-page";

type Props = {
  label: string;
  heading: string;
  title: string;
  documentId: string;
  pageStart: number;
  pageEnd: number;
  boxes: Source["line_boxes"];
  onClose: () => void;
};

/** A printed page beside the text that quotes it. Give it a `key` per passage so it starts at the first page. */
export function PagePanel({
  label,
  heading,
  title,
  documentId,
  pageStart,
  pageEnd,
  boxes,
  onClose,
}: Props) {
  const [page, setPage] = useState(pageStart);
  const panel = useRef<HTMLElement>(null);
  useEffect(() => {
    // On a phone the panel is below the answer; beside it on a wide screen.
    if (!matchMedia("(min-width: 64rem)").matches)
      panel.current?.scrollIntoView({ block: "start" });
  }, []);
  return (
    <section
      ref={panel}
      aria-label={label}
      className="bg-carbon text-paper flex flex-col p-4 sm:p-6 lg:sticky lg:top-0 lg:h-dvh"
    >
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1">
          <h2 className="text-xl">{heading}</h2>
          <p className="mt-1 text-sm">
            {title}, page {page}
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
        <PdfPage documentId={documentId} page={page} boxes={boxes} />
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-x-6">
        {pageEnd > pageStart && (
          <button
            type="button"
            className="min-h-11 underline underline-offset-4"
            onClick={() => setPage(page < pageEnd ? page + 1 : pageStart)}
          >
            {page < pageEnd ? "Next cited page" : "First cited page"}
          </button>
        )}
        <Link
          href={`/library/${documentId}?page=${page}`}
          className="flex min-h-11 items-center underline underline-offset-4"
        >
          Read the whole document
        </Link>
      </div>
    </section>
  );
}
