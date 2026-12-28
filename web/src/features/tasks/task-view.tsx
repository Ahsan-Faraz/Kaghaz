"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type ReactNode } from "react";

import { Stamp } from "@/components/ui/stamp";
import { CheckedAnswer } from "@/features/citations/checked-answer";
import { place } from "@/features/citations/highlight";
import { PagePanel } from "@/features/citations/page-panel";
import { SidePanel } from "@/features/citations/side-panel";
import { ReportAnswer } from "@/features/mistakes/report-answer";
import { DraftLetter } from "@/features/notices/draft-letter";
import type { Run, RunSource, Tool } from "@/lib/api/client";
import { isUrdu, textLanguage } from "@/lib/text";
import { cn } from "@/lib/utils";

import { continueTask, decideTask, isLive, problemQuery, stopTask, taskQuery } from "./queries";
import { StepList } from "./step-list";
import { usesNoticeDate, yearsOf } from "./words";

/** One task: its steps as they happen, a question before anything is written, and the answer. */
export function TaskView({ id }: { id: string }) {
  const { data: run, error } = useQuery(taskQuery(id));
  const [open, setOpen] = useState<RunSource | null>(null);
  if (!run)
    return (
      <Frame>
        <p
          role={error ? "alert" : "status"}
          className={cn("mt-6", error && "text-ribbon font-bold")}
        >
          {error ? error.message : "Opening the task…"}
        </p>
      </Frame>
    );
  const show = (n: number) => setOpen(run.answer?.sources.find((s) => s.number === n) ?? null);
  return (
    <div className={cn(open && "lg:grid lg:grid-cols-2")}>
      <Frame>
        <article className="sheet mt-2 px-5 py-8 sm:px-10">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <h1
              className={cn(
                "max-w-xl text-lg tracking-normal [overflow-wrap:anywhere] [word-spacing:normal]",
                isUrdu(run.question) ? "font-urdu leading-loose" : "font-typed leading-normal",
              )}
              {...textLanguage(run.question)}
            >
              {run.question}
            </h1>
            {run.answer && (
              <Stamp className={run.answer.refusal ? "" : "text-carbon border-carbon"}>
                {run.answer.refusal ? "No answer" : yearsOf(run.answer.tax_year, run.steps)}
              </Stamp>
            )}
          </div>
          {run.notice_id && (
            <p className="mt-3">
              About{" "}
              <Link href={`/notices/${run.notice_id}`} className="underline underline-offset-4">
                one of your notices
              </Link>
            </p>
          )}
          <StepList steps={run.steps} />
          <NextMove run={run} />
          {run.stopped && (
            <p className="mt-6 font-bold">
              Kaghaz reached its limit for one task, so this answer may be incomplete.
            </p>
          )}
          {run.answer && (
            <section aria-label="Answer" className="border-ink/20 mt-8 border-t">
              <CheckedAnswer
                answer={{
                  ...run.answer,
                  tax_year_assumed: run.answer.tax_year_assumed && !usesNoticeDate(run.steps),
                }}
                open={open?.number ?? null}
                onOpen={show}
              />
              <ReportAnswer what={{ run_id: run.id }} />
            </section>
          )}
        </article>
        {run.draft_reply && <DraftLetter draft={run.draft_reply.text} />}
      </Frame>
      {open && <Evidence key={open.number} source={open} onClose={() => setOpen(null)} />}
    </div>
  );
}

function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="gutter mx-auto w-full max-w-5xl min-w-0 pt-6 pb-20">
      <Link
        href="/tasks"
        className="inline-flex min-h-11 items-center underline underline-offset-4"
      >
        All tasks
      </Link>
      {children}
    </div>
  );
}

const QUESTIONS: Partial<Record<Tool, string>> = {
  draft_reply: "May Kaghaz draft a reply to this notice?",
};
const KEY = "min-h-11 rounded-full border-2 px-6 font-bold disabled:opacity-60";

/** What happens next: work to wait for, a decision to make, or a task to pick up again. */
function NextMove({ run }: { run: Run }) {
  const cache = useQueryClient();
  const { data: problem } = useQuery(problemQuery(run.id));
  const decide = useMutation({
    mutationFn: (approved: boolean) => decideTask(cache, run, run.waiting_for!, approved),
  });
  const resume = useMutation({ mutationFn: () => continueTask(cache, run) });
  const busy = decide.isPending || resume.isPending;
  const failure = decide.error ?? resume.error;
  return (
    <div className="mt-6">
      <p role="status" className={cn(run.status !== "running" && "sr-only")}>
        {run.status === "running" &&
          "Working on the next step. Most tasks take about a minute. You can look at other pages in this tab; closing or reloading it stops the task."}
        {run.status === "waiting" && "Kaghaz needs your decision."}
        {run.status === "done" && "The task is done."}
      </p>
      {run.status === "running" && isLive(run.id) && (
        <button
          type="button"
          onClick={() => stopTask(run.id)}
          className={cn(KEY, "border-ink hover:bg-marker mt-3")}
        >
          Stop
        </button>
      )}
      {run.waiting_for && (
        <div role="group" aria-labelledby="decision" className="border-ribbon border-s-4 ps-4">
          <p id="decision" className="text-xl font-bold">
            {QUESTIONS[run.waiting_for] ?? "May Kaghaz go on with the next step?"}
          </p>
          <p className="mt-1">
            You get a letter to complete and check. Kaghaz never sends it. If you say no, you still
            get the answer.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <button
              type="button"
              disabled={busy}
              onClick={() => decide.mutate(true)}
              className={cn(KEY, "bg-ribbon border-ribbon text-white")}
            >
              Yes, draft it
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => decide.mutate(false)}
              className={cn(KEY, "border-ink hover:bg-marker")}
            >
              No, leave it out
            </button>
          </div>
        </div>
      )}
      {run.status === "interrupted" && (
        <div>
          <p role="alert" className="text-lg">
            {problem ?? "This task stopped halfway. The steps above are kept."}
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => resume.mutate()}
            className={cn(KEY, "bg-ribbon border-ribbon mt-3 text-white")}
          >
            Continue the task
          </button>
        </div>
      )}
      {failure && (
        <p role="alert" className="text-ribbon mt-3 font-bold">
          {failure.message}
        </p>
      )}
    </div>
  );
}

/** The printed page behind a citation, or the sum that Kaghaz did itself. */
function Evidence({ source, onClose }: { source: RunSource; onClose: () => void }) {
  if (source.document_id === null || source.page === null)
    return (
      <SidePanel
        label={`Source ${source.number}`}
        heading={source.title}
        subtitle="Kaghaz worked this out itself, so there's no printed page to show."
        onClose={onClose}
      >
        <p className="text-lg whitespace-pre-line">{source.text}</p>
      </SidePanel>
    );
  return (
    <PagePanel
      label={`Source ${source.number}`}
      heading={source.kind === "notice" ? "Your notice" : place(source.text)}
      title={source.title}
      documentId={source.document_id}
      pageStart={source.page}
      pageEnd={Math.max(source.page, ...source.line_boxes.map((box) => box.page))}
      boxes={source.line_boxes}
      onClose={onClose}
    />
  );
}
