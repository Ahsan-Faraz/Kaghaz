"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";

import { PagePanel } from "@/features/citations/page-panel";
import type { HeldFile } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { HeldCard } from "./held-card";
import { heldQuery, type Choice } from "./queries";

const DONE: Record<Choice, string> = {
  release: "was released. Kaghaz is reading it now.",
  reject: "was rejected. It will never be read.",
};

/** Uploads the scan stopped, with the suspicious words and the page they are on. */
export function HeldFiles() {
  const { data: files, error } = useQuery(heldQuery);
  const [open, setOpen] = useState<{ file: HeldFile; page: number } | null>(null);
  const [last, setLast] = useState<{ title: string; choice: Choice } | null>(null);
  return (
    <div className={cn(open && "lg:grid lg:grid-cols-2")}>
      <div className="gutter mx-auto w-full max-w-5xl min-w-0 pt-6 pb-20">
        <Link
          href="/admin"
          className="inline-flex min-h-11 items-center underline underline-offset-4"
        >
          Admin
        </Link>
        <h1 className="mt-2 text-4xl sm:text-5xl">Held files</h1>
        <p className="mt-4 max-w-2xl text-lg">
          These uploads contain text that seems meant for an AI, not for a person. An honest letter
          can be held by mistake, so look at the page before you decide.
        </p>
        <p role="status" className="mt-6 font-bold">
          {last && `“${last.title}” ${DONE[last.choice]}`}
        </p>
        {error && (
          <p role="alert" className="text-ribbon mt-8 font-bold">
            {error.message}
          </p>
        )}
        {!files && !error && <p className="mt-8">Fetching held files…</p>}
        {files?.length === 0 && (
          <p className="sheet mt-8 px-6 py-8 text-lg">Nothing is waiting for you.</p>
        )}
        <ul className="mt-4 grid gap-6">
          {files?.map((file) => (
            <li key={file.document_id}>
              <HeldCard
                file={file}
                onOpen={(page) => setOpen({ file, page })}
                onDecided={(choice) => {
                  setLast({ title: file.title, choice });
                  setOpen(null);
                }}
              />
            </li>
          ))}
        </ul>
      </div>
      {open && (
        <PagePanel
          key={`${open.file.document_id}-${open.page}`}
          label="Page of the held file"
          heading="As a person sees it"
          title={open.file.title}
          documentId={open.file.document_id}
          pageStart={open.page}
          pageEnd={open.page}
          boxes={[]}
          onClose={() => setOpen(null)}
        />
      )}
    </div>
  );
}
