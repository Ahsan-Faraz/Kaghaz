"use client";

import { useEffect, useId, useRef, useState } from "react";

import type { Facts, FactNeeded } from "@/lib/api/client";
import { textLanguage } from "@/lib/text";

type Props = {
  needs: FactNeeded;
  busy: boolean;
  onReply: (facts: Facts) => void;
};

/** One missing fact, asked before any figure is given: buttons, or an amount in rupees. */
export function FactQuestion({ needs, busy, onReply }: Props) {
  const id = useId();
  const [amount, setAmount] = useState("");
  const heading = useRef<HTMLParagraphElement>(null);
  const digits = amount.replace(/[,\s]/g, "");
  const valid = /^\d{1,10}(\.\d{1,2})?$/.test(digits);
  const reply = (value: string | boolean) => onReply({ ...needs.facts, [needs.fact]: value });

  // The button just pressed is gone: put the keyboard and screen reader on the new question.
  useEffect(() => heading.current?.focus(), []);

  return (
    <div className="mt-6 grid gap-4">
      <div>
        <p
          id={id}
          ref={heading}
          tabIndex={-1}
          className="text-xl font-bold outline-none"
          {...textLanguage(needs.question)}
        >
          {needs.question}
        </p>
        <p id={`${id}-why`} className="text-soft mt-1" {...textLanguage(needs.why)}>
          {needs.why}
        </p>
      </div>
      {needs.choices.length > 0 ? (
        <div role="group" aria-labelledby={id} className="flex flex-wrap gap-3">
          {needs.choices.map((choice) => (
            <button
              key={choice.label}
              type="button"
              disabled={busy}
              className="border-ink hover:bg-marker min-h-11 min-w-24 rounded-full border-2 px-6 font-bold disabled:opacity-50"
              onClick={() => reply(choice.value)}
              {...textLanguage(choice.label)}
            >
              {choice.label}
            </button>
          ))}
        </div>
      ) : (
        <form
          className="flex flex-wrap items-center gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid && !busy) reply(digits);
          }}
        >
          <span aria-hidden>Rs.</span>
          <input
            aria-labelledby={id}
            aria-describedby={`${id}-why`}
            inputMode="decimal"
            autoComplete="off"
            value={amount}
            disabled={busy}
            maxLength={16}
            className="border-ink font-typed min-h-11 w-48 border-b-2 bg-transparent px-2 text-xl"
            onChange={(e) => setAmount(e.target.value)}
          />
          <button
            type="submit"
            disabled={busy || !valid}
            className="border-ink hover:bg-marker min-h-11 rounded-full border-2 px-6 font-bold disabled:opacity-50"
          >
            Continue
          </button>
        </form>
      )}
    </div>
  );
}
