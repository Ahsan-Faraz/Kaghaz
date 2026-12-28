import type { ReactNode } from "react";

import { Stamp } from "@/components/ui/stamp";
import { CheckedAnswer } from "@/features/citations/checked-answer";
import type { Answer, Facts } from "@/lib/api/client";
import { isUrdu, textLanguage } from "@/lib/text";
import { cn } from "@/lib/utils";

import { FactQuestion } from "./fact-question";

type Props = {
  question: string;
  answer: Answer;
  open: number | null;
  onOpen: (source: number) => void;
  onReply: (facts: Facts) => void;
  busy: boolean;
  children?: ReactNode;
};

/** One question with its checked answer, or with the fact Kaghaz needs first. */
export function AnswerSheet({ question, answer, open, onOpen, onReply, busy, children }: Props) {
  return (
    <article className="sheet px-5 py-8 sm:px-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h2
          className={cn(
            "max-w-xl text-lg tracking-normal [word-spacing:normal]",
            isUrdu(question) ? "font-urdu leading-loose" : "font-typed leading-normal",
          )}
          {...textLanguage(question)}
        >
          {question}
        </h2>
        <Stamp className={answer.refusal ? "" : "text-carbon border-carbon"}>
          {stampText(answer)}
        </Stamp>
      </div>
      <CheckedAnswer
        answer={answer}
        open={open}
        onOpen={onOpen}
        instead={
          answer.needs && (
            <FactQuestion
              key={answer.needs.fact}
              needs={answer.needs}
              busy={busy}
              onReply={onReply}
            />
          )
        }
      />
      {children}
    </article>
  );
}

function stampText(answer: Answer): string {
  if (answer.needs) return "One question first";
  return answer.refusal ? "No answer" : `Tax year ${answer.tax_year}`;
}
