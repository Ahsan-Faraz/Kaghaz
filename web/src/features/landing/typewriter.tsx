"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";

import { CiteKey } from "@/components/ui/cite-key";
import { keepQuestion } from "@/features/chat/draft";
import { textLanguage } from "@/lib/text";
import { cn } from "@/lib/utils";

import { ROWS, struckKey } from "./keys";
import { MachineBody } from "./machine-body";
import samples from "./samples.json";
import styles from "./typewriter.module.css";

const LINE = 34; // characters before the carriage returns
const LETTER_MS = 38;

/**
 * A working typewriter: type on it with any keyboard, or watch it type a recorded question.
 * `children` stand beside it, above the buttons that pick a question.
 */
export function Typewriter({ children }: { children: ReactNode }) {
  const router = useRouter();
  const [index, setIndex] = useState<number | null>(0); // null: the visitor is typing
  const [text, setText] = useState(samples[0]!.question);
  const [urduKeys, setUrduKeys] = useState(false);
  const [struck, setStruck] = useState<{ key: string | null; count: number }>({
    key: null,
    count: 0,
  });
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const field = useRef<HTMLTextAreaElement>(null);

  const sample = index === null ? null : samples[index]!;
  const finished = sample !== null && text === sample.question;
  const column = text.length % LINE;

  function strike(next: string) {
    setText(next);
    setStruck((s) => ({ key: struckKey(next.at(-1) ?? ""), count: s.count + 1 }));
  }

  function play(chosen: number) {
    clearTimeout(timer.current);
    setIndex(chosen);
    const letters = [...samples[chosen]!.question];
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return setText(letters.join(""));
    setText("");
    const type = (count: number) => {
      strike(letters.slice(0, count).join(""));
      if (count < letters.length) timer.current = setTimeout(() => type(count + 1), LETTER_MS);
      else timer.current = setTimeout(() => setStruck((s) => ({ ...s, key: null })), 120);
    };
    timer.current = setTimeout(() => type(1), 250);
  }

  useEffect(() => {
    // Once, on arrival: `play` only uses setters and refs.
    timer.current = setTimeout(() => play(0), 900);
    return () => clearTimeout(timer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /** The visitor takes over: the recorded question makes room for theirs. */
  function takeOver() {
    clearTimeout(timer.current);
    if (index === null) return;
    setIndex(null);
    setText("");
    setStruck({ key: null, count: 0 });
  }

  function press(letter: string) {
    strike((index === null ? text : "") + letter);
    clearTimeout(timer.current);
    setIndex(null);
    timer.current = setTimeout(() => setStruck((s) => ({ ...s, key: null })), 120);
  }

  function ask() {
    if (text.trim().length < 3) return field.current?.focus();
    keepQuestion(text.trim());
    router.push("/ask");
  }

  return (
    <>
      <div className="max-w-xl">
        {children}
        <div
          role="group"
          aria-label="Recorded questions"
          className="wide:mt-7 mt-3 flex flex-wrap gap-1.5 sm:gap-2"
        >
          {samples.map((s, i) => (
            <button
              key={s.id}
              type="button"
              aria-pressed={index === i}
              onClick={() => play(i)}
              className="border-ink aria-pressed:bg-ink aria-pressed:text-paper min-h-10 rounded-full border-2 px-2.5 text-xs font-bold sm:min-h-11 sm:px-4 sm:text-base"
            >
              <span {...textLanguage(s.label)}>{s.label}</span>
            </button>
          ))}
        </div>
      </div>
      <div className={styles.stage}>
        <div className={styles.machine}>
          <div
            className={cn(styles.carriage, column === 0 && styles.returning)}
            style={{ "--shift": 5 - (column / LINE) * 10 } as CSSProperties}
          >
            <div className={styles.sheet}>
              <label htmlFor="machine-question" className="text-soft block text-xs">
                {sample ? "Recorded. Type your own here." : "Your question"}
              </label>
              <textarea
                id="machine-question"
                ref={field}
                className={styles.input}
                value={text}
                maxLength={1000}
                spellCheck={false}
                onFocus={takeOver}
                onChange={(e) => {
                  clearTimeout(timer.current);
                  setIndex(null);
                  strike(e.target.value);
                }}
                onKeyUp={() => setStruck((s) => ({ ...s, key: null }))}
                onKeyDown={(e) => {
                  if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
                  e.preventDefault();
                  ask();
                }}
                {...textLanguage(text)}
              />
              <div
                className={cn(
                  "transition-opacity duration-300",
                  !finished && sample && "opacity-0",
                )}
              >
                {sample ? <Recorded sample={sample} /> : <AskButton onClick={ask} />}
              </div>
            </div>
            <div className={styles.bail} />
            <div className={styles.platen} />
          </div>
          <div className={styles.body}>
            <MachineBody />
            <span key={struck.count} className={cn(styles.typebar, struck.key && styles.strike)} />
            <div className={styles.name} aria-hidden>
              <span className="font-display">Kaghaz</span>
              <span lang="ur">کاغذ</span>
            </div>
            {/* A picture of the keyboard that also works; screen readers use the text box itself. */}
            <div className={styles.keyboard} aria-hidden>
              {ROWS.map((row, r) => (
                <div key={r} className={styles.row}>
                  {row.map((key) => (
                    <button
                      key={key.en}
                      type="button"
                      tabIndex={-1}
                      onClick={() => press(urduKeys ? key.ur : key.en)}
                      className={cn(styles.key, struck.key === key.en && styles.struck)}
                    >
                      {key.en}
                      <span lang="ur">{key.ur}</span>
                    </button>
                  ))}
                </div>
              ))}
              <div className={styles.row}>
                <button
                  type="button"
                  tabIndex={-1}
                  className={styles.wide}
                  aria-pressed={urduKeys}
                  onClick={() => setUrduKeys(!urduKeys)}
                >
                  {urduKeys ? "Urdu on" : "Urdu off"}
                </button>
                <button
                  type="button"
                  tabIndex={-1}
                  className={styles.space}
                  onClick={() => press(" ")}
                />
                <button type="button" tabIndex={-1} className={styles.wide} onClick={ask}>
                  Ask
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

function Recorded({ sample }: { sample: (typeof samples)[number] }) {
  if (!sample.answer)
    return (
      <p className={cn(styles.typed, "text-ribbon mt-2 font-bold")}>
        No answer: this isn&apos;t in the tax law Kaghaz has read, so it doesn&apos;t guess.
      </p>
    );
  return (
    <>
      <p className={cn(styles.typed, "mt-2 font-bold")} {...textLanguage(sample.answer)}>
        {sample.answer} <CiteKey number={sample.cite ?? 1} />
      </p>
      <p className="text-soft mt-1 text-xs">{shortSource(sample.source)}</p>
    </>
  );
}

/** "Law > Part > Section p.12 [edition]" without the parts in between, so it fits on the sheet. */
function shortSource(source: string | null) {
  const [, page, edition] = /p\.(\d+) \[(.+)\]$/.exec(source ?? "") ?? [];
  const law = source?.split(" > ")[0] ?? "";
  return page ? `${law}, page ${page}. ${edition}` : law;
}

function AskButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="bg-carbon text-paper mt-2 min-h-11 rounded-full px-6 font-bold"
    >
      Ask this question
    </button>
  );
}
