"use client";

import Link from "next/link";
import { useState } from "react";

import type { Source } from "@/lib/api/client";

import { PdfPage } from "./lazy-pdf-page";
import { SidePanel } from "./side-panel";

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
  return (
    <SidePanel
      label={label}
      heading={heading}
      subtitle={`${title}, page ${page}`}
      onClose={onClose}
      footer={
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
      }
    >
      <PdfPage documentId={documentId} page={page} boxes={boxes} />
    </SidePanel>
  );
}
