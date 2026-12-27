"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { meQuery } from "@/lib/auth/me";
import { longDate } from "@/lib/text";
import { cn } from "@/lib/utils";

import { AddNotice } from "./add-notice";
import { uploadsQuery, type Upload } from "./queries";
import { RISKS, timeLeft, TYPES } from "./words";

/** The firm's notices: add one, and see which are urgent. */
export function NoticeDesk() {
  const { data: me } = useQuery(meQuery);
  const { data: uploads, error } = useQuery(uploadsQuery);
  return (
    <div className="gutter mx-auto max-w-5xl pt-8 pb-20">
      <h1 className="text-4xl sm:text-5xl">Your tax notices</h1>
      <p className="mt-4 max-w-2xl text-lg">
        Add a notice from the FBR to see what it asks for, when it&apos;s due and what the law says.
      </p>
      {me && me.role !== "viewer" && <AddNotice />}
      {error && (
        <p role="alert" className="text-ribbon mt-10 font-bold">
          {error.message}
        </p>
      )}
      {!uploads && !error && (
        <p role="status" className="mt-10">
          Fetching your notices…
        </p>
      )}
      {uploads?.length === 0 && <p className="mt-10 font-bold">There are no notices here yet.</p>}
      {uploads && uploads.length > 0 && (
        <ul aria-label="Notices" className="mt-10 grid gap-4">
          {uploads.map((upload) => (
            <li key={upload.file.id} className="sheet px-5 py-5 sm:px-8">
              <UploadRow upload={upload} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function UploadRow({ upload }: { upload: Upload }) {
  const { file, notice } = upload;
  const title = <span className="[overflow-wrap:anywhere]">{file.title}</span>;
  if (file.status !== "ready" || notice?.status !== "ready")
    return (
      <>
        <h2 className="text-xl">
          {notice?.status === "failed" && file.status === "ready" ? (
            <Link href={`/notices/${notice.id}`} className="underline underline-offset-4">
              {title}
            </Link>
          ) : (
            title
          )}
        </h2>
        <p role="status" className="mt-2">
          {progress(upload)}
        </p>
      </>
    );
  const days = notice.days_left ?? null;
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-8 gap-y-3">
      <div className="min-w-0 flex-1 basis-64">
        <h2 className="text-xl">
          <Link href={`/notices/${notice.id}`} className="underline underline-offset-4">
            {title}
          </Link>
        </h2>
        <p className="mt-2">
          {[TYPES[notice.notice_type ?? "other"], notice.risk_level && RISKS[notice.risk_level]]
            .filter(Boolean)
            .join(", ")}
        </p>
      </div>
      <p className="sm:text-end">
        {days === null ? (
          "No deadline found"
        ) : (
          <>
            <span className={cn("font-display block text-2xl", days <= 7 && "text-ribbon")}>
              {timeLeft(days)}
            </span>
            {longDate(notice.deadline!)}
          </>
        )}
      </p>
    </div>
  );
}

function progress({ file, notice, slow }: Upload): string {
  if (file.status === "quarantined")
    return "Held, because it seems to contain instructions for the AI. Your admin must look at it.";
  if (file.error_code === "rejected_by_admin") return "Rejected by your admin, so it's never read.";
  if (file.status === "failed") return "This file couldn't be read.";
  if (notice?.status === "failed") return "Kaghaz couldn't read this notice. Open it to try again.";
  if (slow)
    return "Still waiting. The part of Kaghaz that reads files may be off. To start it, run: docker compose --profile ingest up -d worker";
  if (file.status === "queued") return "Waiting to be read…";
  if (file.status === "processing")
    return `Reading page ${Math.max(1, file.pages_processed)} of ${file.page_count}…`;
  return "Working out what it says. This takes about a minute…";
}
