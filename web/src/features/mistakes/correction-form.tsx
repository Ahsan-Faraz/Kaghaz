"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import type { Correction, FailedStage, ReportDetail } from "@/lib/api/client";

import { confirmMistake, findCause, rejectReport } from "./queries";
import { STAGES } from "./words";

const shape = z
  .object({
    covered: z.enum(["yes", "no"]),
    correct_answer: z.string().trim().max(1000),
    law_quote: z.string().trim().max(300, "Use 300 characters or fewer."),
    tax_year: z
      .string()
      .regex(/^(19[89]|20\d)\d$/, "Enter the year the tax year ends in, such as 2027."),
  })
  .superRefine((v, ctx) => {
    if (v.covered === "no") return;
    if (!v.correct_answer)
      ctx.addIssue({
        code: "custom",
        path: ["correct_answer"],
        message: "Enter the right answer.",
      });
    if (v.law_quote.length < 8)
      ctx.addIssue({
        code: "custom",
        path: ["law_quote"],
        message: "Copy at least 8 characters.",
      });
  });
type Values = z.infer<typeof shape>;

const toCorrection = (v: Values): Correction => ({
  should_refuse: v.covered === "no",
  correct_answer: v.covered === "yes" ? v.correct_answer : null,
  law_quote: v.covered === "yes" ? v.law_quote : null,
  tax_year: Number(v.tax_year),
});

/** The reviewer gives the right answer, Kaghaz suggests what failed, the reviewer decides. */
export function CorrectionForm({ report }: { report: ReportDetail }) {
  const cache = useQueryClient();
  const refresh = () => cache.invalidateQueries({ queryKey: ["reports"] });
  const form = useForm<Values>({
    resolver: zodResolver(shape),
    defaultValues: {
      covered: "yes",
      correct_answer: "",
      law_quote: "",
      tax_year: String(report.tax_year),
    },
  });
  const [cause, setCause] = useState<FailedStage | null>(null);
  const [clean, setClean] = useState(false);
  const check = useMutation({
    mutationFn: (v: Values) => findCause(report.id, toCorrection(v)),
    onSuccess: (found) => setCause(found.cause),
  });
  const confirm = useMutation({
    mutationFn: ({ values, stage }: { values: Values; stage: FailedStage }) =>
      confirmMistake(report.id, toCorrection(values), stage),
    onSuccess: refresh,
  });
  const reject = useMutation({ mutationFn: () => rejectReport(report.id), onSuccess: refresh });
  const { errors } = form.formState;
  const covered = useWatch({ control: form.control, name: "covered" }) === "yes";
  const problem = check.error ?? confirm.error ?? reject.error;
  const field =
    "border-ink aria-invalid:border-ribbon block w-full border-b-2 bg-transparent text-lg";

  return (
    <section className="sheet mt-6 px-5 py-8 sm:px-10">
      <h2 className="text-2xl">What should it have said?</h2>
      <form
        noValidate
        className="mt-6 grid gap-6"
        // A changed correction makes the last suggestion out of date.
        onChange={() => {
          check.reset();
          setCause(null);
        }}
        onSubmit={form.handleSubmit((values) => check.mutate(values))}
      >
        <fieldset className="flex flex-wrap gap-x-8">
          <legend className="font-bold">
            {report.notice_id
              ? "Can the law or the notice answer this?"
              : "Does the law answer this question?"}
          </legend>
          <Choice label="Yes">
            <input type="radio" value="yes" {...form.register("covered")} />
          </Choice>
          <Choice label="No, it should have given no answer">
            <input type="radio" value="no" {...form.register("covered")} />
          </Choice>
        </fieldset>
        {covered && (
          <>
            <Labelled label="The right answer" id="right" error={errors.correct_answer?.message}>
              <textarea
                id="right"
                rows={2}
                dir="auto"
                aria-invalid={Boolean(errors.correct_answer)}
                aria-describedby="right-error"
                className={field}
                {...form.register("correct_answer")}
              />
            </Labelled>
            <Labelled
              label={
                report.notice_id
                  ? "The words in the law or the notice that prove it, copied exactly"
                  : "The words in the law that prove it, copied exactly"
              }
              id="quote"
              error={errors.law_quote?.message}
            >
              <textarea
                id="quote"
                rows={2}
                dir="auto"
                aria-invalid={Boolean(errors.law_quote)}
                aria-describedby="quote-error"
                className={field}
                {...form.register("law_quote")}
              />
            </Labelled>
          </>
        )}
        <Labelled label="The right tax year" id="year" error={errors.tax_year?.message}>
          <input
            id="year"
            inputMode="numeric"
            aria-invalid={Boolean(errors.tax_year)}
            aria-describedby="year-error"
            className={`${field} max-w-32`}
            {...form.register("tax_year")}
          />
        </Labelled>
        <div className="flex flex-wrap gap-3">
          <button
            type="submit"
            disabled={check.isPending}
            className="bg-carbon text-paper min-h-11 rounded-full px-6 font-bold disabled:opacity-60"
          >
            {check.isPending ? "Comparing with the law…" : "Find what failed"}
          </button>
          <button
            type="button"
            disabled={reject.isPending}
            onClick={() => reject.mutate()}
            className="border-ink min-h-11 rounded-full border-2 px-6 font-bold disabled:opacity-60"
          >
            The answer was right
          </button>
        </div>
      </form>
      {check.data && cause && (
        <div className="border-ink/20 mt-8 grid justify-items-start gap-5 border-t pt-6">
          <p role="status" className="text-lg">
            <span className="bg-marker px-1 font-bold">Kaghaz thinks:</span> {check.data.reason}
          </p>
          {check.data.found_in.length > 0 && (
            <div>
              <p className="font-bold">Your words were found in</p>
              <ul className="list-disc ps-5">
                {check.data.found_in.map((place) => (
                  <li key={place}>{place}</li>
                ))}
              </ul>
            </div>
          )}
          <fieldset>
            <legend className="font-bold">What failed? You decide.</legend>
            {(Object.keys(STAGES) as FailedStage[]).map((stage) => (
              <Choice key={stage} label={STAGES[stage]}>
                <input
                  type="radio"
                  name="cause"
                  checked={cause === stage}
                  onChange={() => setCause(stage)}
                />
              </Choice>
            ))}
          </fieldset>
          <Choice label="I've checked: no names or other personal details are left in the question or answer">
            <input type="checkbox" checked={clean} onChange={(e) => setClean(e.target.checked)} />
          </Choice>
          <button
            type="button"
            disabled={!clean || confirm.isPending}
            onClick={form.handleSubmit((values) => confirm.mutate({ values, stage: cause }))}
            className="bg-ribbon min-h-11 rounded-full px-6 font-bold text-white disabled:opacity-60"
          >
            {confirm.isPending ? "Saving…" : "Confirm mistake"}
          </button>
        </div>
      )}
      {problem && (
        <p role="alert" className="text-ribbon mt-6 font-bold">
          {problem.message}
        </p>
      )}
    </section>
  );
}

function Choice({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="accent-ribbon flex min-h-11 items-center gap-3 [&>input]:size-5 [&>input]:shrink-0">
      {children}
      {label}
    </label>
  );
}

type LabelledProps = { label: string; id: string; error: string | undefined; children: ReactNode };

function Labelled({ label, id, error, children }: LabelledProps) {
  return (
    <div>
      <label htmlFor={id} className="font-bold">
        {label}
      </label>
      {children}
      <p id={`${id}-error`} className="text-ribbon mt-1 text-sm font-bold">
        {error}
      </p>
    </div>
  );
}
