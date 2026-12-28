"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";

import { Stamp } from "@/components/ui/stamp";
import type { ReportDetail } from "@/lib/api/client";
import { StepList } from "@/features/tasks/step-list";
import { yearsOf } from "@/features/tasks/words";
import { textLanguage } from "@/lib/text";

import { CorrectionForm } from "./correction-form";
import { fetchTestCase, reportQuery } from "./queries";
import { STAGES, STATUS } from "./words";

/** One reported answer: what was said, the law it used, and the reviewer's decision. */
export function ReportReview({ id }: { id: string }) {
  const { data: report, error } = useQuery(reportQuery(id));
  return (
    <div className="gutter mx-auto w-full max-w-5xl pt-6 pb-20">
      <Link href="/mistakes" className="inline-flex min-h-11 items-center underline">
        All reports
      </Link>
      {error && (
        <p role="alert" className="text-ribbon mt-6 font-bold">
          {error.message}
        </p>
      )}
      {!report && !error && <p role="status">Loading the report…</p>}
      {report && (
        <>
          <Reported report={report} />
          {report.status === "new" ? (
            <CorrectionForm report={report} />
          ) : (
            <Decision report={report} />
          )}
          <Passages report={report} />
        </>
      )}
    </div>
  );
}

function Reported({ report }: { report: ReportDetail }) {
  return (
    <article className="sheet mt-2 px-5 py-8 sm:px-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h1
          className="font-typed! max-w-xl text-xl leading-normal tracking-normal [word-spacing:normal]"
          {...textLanguage(report.question_masked)}
        >
          {report.question_masked}
        </h1>
        <Stamp className={report.status === "new" ? "" : "text-carbon border-carbon"}>
          {STATUS[report.status]}
        </Stamp>
      </div>
      {report.notice_id && (
        <p className="mt-3">
          A task about{" "}
          <Link href={`/notices/${report.notice_id}`} className="underline underline-offset-4">
            a notice
          </Link>
        </p>
      )}
      {report.steps && <StepList steps={report.steps} />}
      <p
        className="mt-5 text-lg font-bold whitespace-pre-line"
        {...textLanguage(report.answer_masked)}
      >
        {report.answer_masked || "Kaghaz gave no answer."}
      </p>
      <p className="text-soft mt-2 text-sm">
        {report.steps
          ? yearsOf(report.tax_year, report.steps)
          : `Answered from the law for tax year ${report.tax_year}`}
      </p>
      {report.comment_masked && (
        <p className="mt-5">
          <span className="bg-marker px-1">Reported because:</span>{" "}
          <bdi>{report.comment_masked}</bdi>
        </p>
      )}
    </article>
  );
}

function Decision({ report }: { report: ReportDetail }) {
  const cache = useQueryClient();
  const save = useMutation({
    mutationFn: async () => {
      const testCase = await fetchTestCase(report.id);
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(testCase, null, 2)], { type: "application/json" }),
      );
      const link = Object.assign(document.createElement("a"), {
        href: url,
        download: `${String(testCase.id)}.json`,
      });
      link.click();
      URL.revokeObjectURL(url);
    },
    onSuccess: () => cache.invalidateQueries({ queryKey: ["reports"] }),
  });
  if (report.status === "rejected")
    return (
      <p className="sheet mt-6 px-5 py-6 text-lg sm:px-10">The answer was right. No test needed.</p>
    );
  return (
    <section className="sheet mt-6 grid justify-items-start gap-4 px-5 py-8 sm:px-10">
      <h2 className="text-2xl">Confirmed mistake</h2>
      <p>
        <strong>What failed:</strong> {report.confirmed_cause && STAGES[report.confirmed_cause]}
      </p>
      <p>
        <strong>Right answer:</strong>{" "}
        <bdi>{report.correct_answer ?? "No answer: the law doesn't cover this."}</bdi>
      </p>
      {report.notice_id ? (
        <p>This was about a notice, which stays private, so it doesn&apos;t become a test.</p>
      ) : (
        <>
          <button
            type="button"
            disabled={save.isPending}
            onClick={() => save.mutate()}
            className="bg-carbon text-paper min-h-11 rounded-full px-6 font-bold disabled:opacity-60"
          >
            Save test case
          </button>
          <p className="text-soft text-sm">
            Then add the saved file to the project with{" "}
            <code className="text-ink">uv run kaghaz-eval add-regression</code> and its path.
          </p>
        </>
      )}
      {save.error && (
        <p role="alert" className="text-ribbon font-bold">
          {save.error.message}
        </p>
      )}
    </section>
  );
}

function Passages({ report }: { report: ReportDetail }) {
  return (
    <section className="mt-12">
      <h2 className="text-2xl">The law it was given</h2>
      {report.passages.length === 0 && <p className="mt-4">The search found nothing to show it.</p>}
      <ul className="mt-4 grid gap-3">
        {report.passages.map((p) => (
          <li key={p.chunk_id} className="sheet">
            <details className="px-5 py-3 sm:px-8">
              <summary className="min-h-11 cursor-pointer content-center font-bold">
                {p.text.split("\n", 1)[0]}
                {p.cited && <span className="bg-marker ms-2 px-1 font-normal">cited</span>}
              </summary>
              <p className="mt-2 whitespace-pre-line">{p.text.split("\n").slice(1).join("\n")}</p>
              {p.document_id ? (
                <Link
                  href={`/library/${p.document_id}?page=${p.page}`}
                  className="inline-flex min-h-11 items-center underline underline-offset-4"
                >
                  Open page {p.page} in the law library
                </Link>
              ) : (
                <p className="text-soft mt-2 text-sm">Kaghaz worked this out itself.</p>
              )}
            </details>
          </li>
        ))}
      </ul>
    </section>
  );
}
