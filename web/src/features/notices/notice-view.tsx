"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { PagePanel } from "@/features/citations/page-panel";
import type { Notice, NoticeContent } from "@/lib/api/client";
import { meQuery } from "@/lib/auth/me";
import { cn } from "@/lib/utils";

import { DraftReply } from "./draft-reply";
import { NoticeSheet } from "./notice-sheet";
import { noticeQuery } from "./queries";
import { ReadAgain } from "./read-again";

type Source = NoticeContent["sources"][number];

const FAILURES: Record<string, string> = {
  no_text: "No text was found on its pages. Try a clearer scan.",
  model_unavailable: "The AI model wasn't running. Start Ollama, then read the notice again.",
  held_for_review:
    "It's held, because it seems to contain instructions for the AI. Your admin must look at it.",
};

/** One notice: what it says, the law behind it on the printed page, and a draft reply. */
export function NoticeView({ id }: { id: string }) {
  const { data: notice, error } = useQuery(noticeQuery(id));
  const { data: me } = useQuery(meQuery);
  const [open, setOpen] = useState<Source | null>(null);
  if (error)
    return (
      <Frame>
        <p role="alert" className="text-ribbon mt-6 font-bold">
          {error.message}
        </p>
      </Frame>
    );
  if (!notice)
    return (
      <Frame>
        <p role="status" className="mt-6">
          Opening the notice…
        </p>
      </Frame>
    );
  const canWrite = me !== undefined && me.role !== "viewer";
  return (
    <div className={cn(open && "lg:grid lg:grid-cols-2")}>
      <Frame>
        {notice.content ? (
          <>
            <NoticeSheet
              notice={notice}
              content={notice.content}
              open={open?.number ?? null}
              onOpen={setOpen}
            />
            {canWrite && <DraftReply id={id} />}
          </>
        ) : (
          <Unread notice={notice} />
        )}
        {canWrite && notice.error_code !== "held_for_review" && !isReading(notice) && (
          <ReadAgain notice={notice} />
        )}
      </Frame>
      {open && (
        <PagePanel
          key={open.number}
          label={`Source ${open.number}`}
          heading={open.is_notice ? "Your notice" : `Section ${open.section}`}
          title={open.title ?? "The notice you added"}
          documentId={open.document_id}
          pageStart={open.page}
          pageEnd={Math.max(open.page, ...open.line_boxes.map((box) => box.page))}
          boxes={open.line_boxes}
          onClose={() => setOpen(null)}
        />
      )}
    </div>
  );
}

const isReading = ({ status }: Notice) => status === "queued" || status === "processing";

function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="gutter mx-auto w-full max-w-5xl min-w-0 pt-6 pb-20">
      <Link
        href="/notices"
        className="inline-flex min-h-11 items-center underline underline-offset-4"
      >
        All notices
      </Link>
      {children}
    </div>
  );
}

function Unread({ notice }: { notice: Notice }) {
  return (
    <div className="sheet mt-2 px-5 py-8 sm:px-10">
      <h1 className="text-3xl">
        {isReading(notice) ? "Reading your notice…" : "Kaghaz couldn't read this notice"}
      </h1>
      <p role="status" className="mt-4 text-lg">
        {isReading(notice)
          ? "This takes about a minute. The page updates by itself."
          : (FAILURES[notice.error_code ?? ""] ?? "Something went wrong. Read the notice again.")}
      </p>
    </div>
  );
}
