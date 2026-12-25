"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import type { CaseTopic, Court, Judgment } from "@/lib/api/client";

import { correctFacts } from "./queries";
import { COURTS, TOPICS } from "./words";

const field = "border-ink bg-paper mt-1 block min-h-11 w-full border-b-2 px-1";

/** A person's own reading of a case file replaces what the rules found. */
export function FactsForm({ judgment, onSaved }: { judgment: Judgment; onSaved: () => void }) {
  const cache = useQueryClient();
  const save = useMutation({
    mutationFn: (form: FormData) =>
      correctFacts(judgment.document_id, {
        court: (String(form.get("court")) || null) as Court | null,
        case_no: String(form.get("case_no")).trim() || null,
        decided_on: String(form.get("decided_on")) || null,
        topics: form.getAll("topics") as CaseTopic[],
      }),
    onSuccess: async () => {
      await cache.invalidateQueries({ queryKey: ["judgments"] });
      onSaved();
    },
  });
  const id = (name: string) => `${name}-${judgment.document_id}`;
  return (
    <form action={(form) => save.mutate(form)} className="mt-2 grid gap-5 sm:grid-cols-2">
      <label htmlFor={id("court")} className="font-bold">
        Court
        <select
          id={id("court")}
          name="court"
          defaultValue={judgment.court ?? ""}
          className={`${field} font-normal`}
        >
          <option value="">Not known</option>
          {Object.entries(COURTS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label htmlFor={id("case_no")} className="font-bold">
        Case number
        <input
          id={id("case_no")}
          name="case_no"
          maxLength={80}
          defaultValue={judgment.case_no ?? ""}
          className={`${field} font-normal`}
        />
      </label>
      <label htmlFor={id("decided_on")} className="font-bold">
        Date of the decision
        <input
          id={id("decided_on")}
          name="decided_on"
          type="date"
          defaultValue={judgment.decided_on ?? ""}
          className={`${field} font-normal`}
        />
      </label>
      <fieldset className="sm:col-span-2">
        <legend className="font-bold">What it is about (up to 4)</legend>
        <div className="grid sm:grid-cols-2">
          {Object.entries(TOPICS).map(([value, label]) => (
            <label key={value} className="accent-ribbon flex min-h-11 items-center gap-3">
              <input
                type="checkbox"
                name="topics"
                value={value}
                defaultChecked={judgment.topics.includes(value as CaseTopic)}
                className="size-5 shrink-0"
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="sm:col-span-2">
        <button
          type="submit"
          disabled={save.isPending}
          className="bg-carbon text-paper min-h-11 rounded-full px-6 font-bold disabled:opacity-60"
        >
          {save.isPending ? "Saving…" : "Save details"}
        </button>
        {save.error && (
          <p role="alert" className="text-ribbon mt-3 font-bold">
            {save.error.message}
          </p>
        )}
      </div>
    </form>
  );
}
