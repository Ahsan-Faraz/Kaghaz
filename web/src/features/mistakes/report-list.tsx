"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { Stamp } from "@/components/ui/stamp";
import { textLanguage } from "@/lib/text";
import { cn } from "@/lib/utils";

import { reportsQuery } from "./queries";
import { STAGES, STATUS } from "./words";

/** Every reported answer, newest first. */
export function ReportList() {
  const { data: reports, error } = useQuery(reportsQuery);
  return (
    <div className="gutter mx-auto w-full max-w-5xl pt-8 pb-20">
      <h1 className="text-4xl sm:text-5xl">Every mistake becomes a test</h1>
      <p className="mt-4 max-w-2xl text-lg">
        Check each reported answer against the law. A confirmed mistake is tested again on every
        change, so once it&apos;s fixed it stays fixed.
      </p>
      {error && (
        <p role="alert" className="text-ribbon mt-8 font-bold">
          {error.message}
        </p>
      )}
      {!reports && !error && (
        <p role="status" className="mt-8">
          Loading reports…
        </p>
      )}
      {reports?.length === 0 && (
        <p className="sheet mt-8 px-6 py-8 text-lg">
          No reports yet. When an answer looks wrong, choose “Wrong answer?” under it.
        </p>
      )}
      <ul className="mt-8 grid gap-4">
        {reports?.map((r) => (
          <li key={r.id}>
            <Link
              href={`/mistakes/${r.id}`}
              className="sheet hover:bg-marker flex flex-wrap items-center justify-between gap-4 px-5 py-5 sm:px-8"
            >
              <span className="min-w-0 flex-1 basis-64">
                <span className="block text-lg font-bold" {...textLanguage(r.question_masked)}>
                  {r.question_masked}
                </span>
                <span className="text-soft mt-1 block text-sm">
                  Tax year {r.tax_year}
                  {r.confirmed_cause && `. ${STAGES[r.confirmed_cause]}`}
                </span>
              </span>
              <Stamp className={cn(r.status !== "new" && "text-carbon border-carbon")}>
                {STATUS[r.status]}
              </Stamp>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
