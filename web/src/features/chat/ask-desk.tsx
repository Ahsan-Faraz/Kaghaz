"use client";

import { useMutation } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { ReportAnswer } from "@/features/mistakes/report-answer";
import { SourcePanel } from "@/features/citations/source-panel";
import { api, RequestFailed, type Answer, type Facts } from "@/lib/api/client";
import { textLanguage } from "@/lib/text";
import { cn } from "@/lib/utils";

import { AnswerSheet } from "./answer-sheet";
import { takeQuestion } from "./draft";

const STARTERS = [
  "How many days must I stay in Pakistan to be a tax resident?",
  "Sales tax ka record kitne saal tak rakhna zaroori hai?",
  "ٹیکس سال کب ختم ہوتا ہے؟",
];

const FACT_ERRORS = {
  422: "Those amounts don't fit together. Basic salary and medical allowance can't be more than the whole salary.",
};

type Asked = { question: string; facts?: Facts; turn?: number };
type Turn = { id: number; question: string; answer: Answer };

async function askQuestion({ question, facts }: Asked): Promise<Answer> {
  const { data, response } = await api
    .POST("/api/v1/chat/answers", { body: { question, facts: facts ?? null } })
    .catch(() => {
      throw new Error("Kaghaz can't be reached. Check that the app is running, then ask again.");
    });
  if (!data) throw new RequestFailed(response.status, facts && FACT_ERRORS);
  return data as Answer; // openapi-fetch widens the four box coordinates to number[]
}

/** Ask questions and read the answers beside the page they cite. */
export function AskDesk() {
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [open, setOpen] = useState<{ turn: number; source: number } | null>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const ask = useMutation({
    mutationFn: askQuestion,
    onSuccess: (answer, asked) => {
      if (asked.turn !== undefined) {
        // A reply to our own question: the answer takes the place of that question.
        setTurns((old) => old.map((t) => (t.id === asked.turn ? { ...t, answer } : t)));
        return;
      }
      setTurns((old) => [{ id: old.length, question: asked.question, answer }, ...old]);
      setQuestion("");
    },
  });

  useEffect(() => {
    // After the first paint: the server can't know what this tab has kept.
    const kept = takeQuestion();
    if (kept) queueMicrotask(() => setQuestion(kept));
    field.current?.focus();
  }, []);

  function submit() {
    const asked = question.trim();
    if (asked.length < 3 || ask.isPending) return;
    setOpen(null);
    ask.mutate({ question: asked });
  }

  const source = turns
    .find((t) => t.id === open?.turn)
    ?.answer.sources.find((s) => s.number === open?.source);

  return (
    <div className={cn("grid grid-cols-[minmax(0,1fr)]", source && "lg:grid-cols-2")}>
      <div className={cn("gutter w-full pt-8 pb-20", !source && "mx-auto max-w-5xl")}>
        <h1 className="text-4xl sm:text-5xl">What do you want to know?</h1>
        <form
          className="mt-6"
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <div className="sheet px-5 pt-5 pb-8 sm:px-8">
            <label htmlFor="question" className="text-soft text-sm">
              Your question, in English, Urdu or Roman Urdu
            </label>
            <textarea
              id="question"
              ref={field}
              value={question}
              maxLength={1000}
              rows={3}
              disabled={ask.isPending}
              className="caret-ribbon block w-full resize-none bg-transparent text-xl leading-normal outline-none"
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
                e.preventDefault();
                submit();
              }}
              {...textLanguage(question)}
            />
          </div>
          {/* the roller */}
          <div className="bg-ink text-paper relative -mx-2 flex min-h-16 flex-wrap items-center justify-between gap-3 rounded-xl px-5 py-2.5">
            <p role="status" className="text-sm">
              {ask.isPending ? <Waiting /> : "Leave out CNIC, phone and account numbers."}
            </p>
            <button
              type="submit"
              disabled={ask.isPending || question.trim().length < 3}
              className="bg-enamel min-h-11 rounded-full px-8 text-lg font-bold text-white shadow-[0_4px_0_#8f1e15] active:translate-y-1 active:shadow-none disabled:opacity-50"
            >
              Ask
            </button>
          </div>
        </form>
        {ask.error && (
          <p role="alert" className="text-ribbon mt-6 font-bold">
            {ask.error.message}
          </p>
        )}
        {turns.length === 0 && !ask.isPending && (
          <section className="mt-12">
            <h2 className="text-2xl">Or start with one of these</h2>
            <ul className="mt-4 grid gap-4 sm:grid-cols-3">
              {STARTERS.map((starter) => (
                <li key={starter} className="grid">
                  <button
                    type="button"
                    className="sheet border-ribbon hover:bg-marker min-h-28 border-t-4 px-5 py-4 text-start"
                    onClick={() => {
                      setQuestion(starter);
                      field.current?.focus();
                    }}
                    {...textLanguage(starter)}
                  >
                    {starter}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
        <div aria-live="polite" className="mt-10 grid gap-8">
          {turns.map((turn) => (
            <AnswerSheet
              key={turn.id}
              question={turn.question}
              answer={turn.answer}
              open={open?.turn === turn.id ? open.source : null}
              onOpen={(n) => setOpen({ turn: turn.id, source: n })}
              busy={ask.isPending}
              onReply={(facts) => ask.mutate({ question: turn.question, facts, turn: turn.id })}
            >
              {!turn.answer.needs && <ReportAnswer what={{ answer_id: turn.answer.answer_id }} />}
            </AnswerSheet>
          ))}
        </div>
      </div>
      {source && open && (
        <SourcePanel
          key={`${open.turn}-${open.source}`}
          source={source}
          onClose={() => setOpen(null)}
        />
      )}
    </div>
  );
}

function Waiting() {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    const clock = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(clock);
  }, []);
  return (
    <>
      Reading the law and checking the answer. This usually takes 30 to 60 seconds.{" "}
      <span aria-hidden className="tabular-nums">
        {seconds}s
      </span>
    </>
  );
}
