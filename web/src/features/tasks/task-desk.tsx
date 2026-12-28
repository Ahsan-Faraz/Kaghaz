"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { dayOf, textLanguage } from "@/lib/text";
import { cn } from "@/lib/utils";

import { readNoticesQuery, startTask, tasksQuery } from "./queries";
import { STATUS } from "./words";

// From the practice tasks in eval/agent.jsonl, so their results are known.
const ABOUT_LAW = [
  "I received an order under the Sales Tax Act on 10 December 2026. By which date must I appeal to the Commissioner (Appeals)?",
  "What does section 24 of the Sales Tax Act say about how long records must be kept?",
];
const ABOUT_NOTICE = [
  "What must I do, and by when?",
  "Explain what the law says about this notice, and draft a reply.",
];

/** Give Kaghaz a task that takes several steps, and find earlier ones. */
export function TaskDesk() {
  const router = useRouter();
  const cache = useQueryClient();
  const [task, setTask] = useState("");
  const [notice, setNotice] = useState("");
  const { data: notices } = useQuery(readNoticesQuery);
  const start = useMutation({
    mutationFn: () => startTask(cache, task.trim(), notice || null),
    onSuccess: (id) => router.push(`/tasks/${id}`),
  });
  const ready = task.trim().length >= 3 && !start.isPending;

  return (
    <div className="gutter mx-auto max-w-5xl pt-8 pb-20">
      <h1 className="text-4xl sm:text-5xl">Give Kaghaz a task</h1>
      <p className="mt-4 max-w-2xl text-lg">
        For work that takes a few steps: reading a notice, looking up its sections, comparing years,
        drafting a reply. You see every step, and nothing is drafted without your OK.
      </p>
      <form
        className="sheet mt-8 grid gap-6 px-5 py-6 sm:px-8"
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) start.mutate();
        }}
      >
        <div>
          <label htmlFor="task" className="font-bold">
            The task, in English, Urdu or Roman Urdu
          </label>
          <textarea
            id="task"
            aria-describedby="task-help"
            value={task}
            maxLength={1000}
            rows={3}
            disabled={start.isPending}
            onChange={(e) => setTask(e.target.value)}
            className="border-ink mt-2 block w-full border-b-2 bg-transparent text-xl leading-normal"
            {...textLanguage(task)}
          />
          <p id="task-help" className="text-soft mt-2 text-sm">
            Leave out names, CNIC, phone and account numbers.
          </p>
        </div>
        {notices && notices.length > 0 && (
          <div>
            <label htmlFor="task-notice" className="font-bold">
              Is it about one of your notices?
            </label>
            <select
              id="task-notice"
              value={notice}
              disabled={start.isPending}
              onChange={(e) => setNotice(e.target.value)}
              className="border-ink mt-2 block min-h-11 w-full max-w-md border-2 bg-white px-3"
            >
              <option value="">No, only about the law</option>
              {notices.map(({ id, title }) => (
                <option key={id} value={id}>
                  {title}
                </option>
              ))}
            </select>
          </div>
        )}
        <div>
          <p className="text-soft text-sm">For example:</p>
          <ul className="mt-1 grid justify-items-start">
            {(notice ? ABOUT_NOTICE : ABOUT_LAW).map((example) => (
              <li key={example}>
                <button
                  type="button"
                  disabled={start.isPending}
                  onClick={() => setTask(example)}
                  className="min-h-11 py-1 text-start underline underline-offset-4"
                >
                  {example}
                </button>
              </li>
            ))}
          </ul>
        </div>
        <button
          type="submit"
          disabled={!ready}
          className="bg-ribbon min-h-12 justify-self-start rounded-full px-8 font-bold text-white disabled:opacity-60"
        >
          {start.isPending ? "Starting…" : "Start the task"}
        </button>
        {start.error && (
          <p role="alert" className="text-ribbon font-bold">
            {start.error.message}
          </p>
        )}
      </form>
      <EarlierTasks />
    </div>
  );
}

function EarlierTasks() {
  const { data: tasks, error } = useQuery(tasksQuery);
  if (error)
    return (
      <p role="alert" className="text-ribbon mt-10 font-bold">
        {error.message}
      </p>
    );
  if (!tasks?.length) return null;
  return (
    <section aria-labelledby="earlier" className="mt-12">
      <h2 id="earlier" className="text-2xl">
        Your last tasks
      </h2>
      <p className="text-soft mt-2 text-sm">Only you can see these.</p>
      <ul className="mt-4 grid gap-4">
        {tasks.map(({ id, question, status, created_at }) => (
          <li
            key={id}
            className="sheet flex flex-wrap items-start justify-between gap-x-8 gap-y-2 px-5 py-4 sm:px-8"
          >
            <Link
              href={`/tasks/${id}`}
              className="min-w-0 flex-1 basis-64 text-lg [overflow-wrap:anywhere] underline underline-offset-4"
              {...textLanguage(question)}
            >
              {question}
            </Link>
            <p className="sm:text-end">
              <span className={cn("block font-bold", status === "waiting" && "text-ribbon")}>
                {STATUS[status]}
              </span>
              <span className="text-soft text-sm">{dayOf(created_at)}</span>
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}
