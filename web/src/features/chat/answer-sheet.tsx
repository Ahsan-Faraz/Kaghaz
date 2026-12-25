import Link from "next/link";
import type { ReactNode } from "react";

import { CiteButton } from "@/components/ui/cite-key";
import { Stamp } from "@/components/ui/stamp";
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

const REFUSALS: Record<NonNullable<Answer["refusal"]>, string> = {
  nothing_relevant: "Nothing in the law library matches this question.",
  not_in_sources: "The passages found don't answer this question.",
  not_supported: "A draft answer didn't match the law it cited, so it was thrown away.",
  no_law_for_year: "The law library has no edition for that tax year.",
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
      {answer.court_rulings.map((ruling) => (
        <CourtRuling key={ruling.source_url} ruling={ruling} />
      ))}
      {answer.needs ? (
        <FactQuestion key={answer.needs.fact} needs={answer.needs} busy={busy} onReply={onReply} />
      ) : answer.refusal ? (
        <div className="mt-6 grid gap-3 text-lg">
          <p>{REFUSALS[answer.refusal]}</p>
          {answer.clarifying_question && (
            <p className="font-bold" {...textLanguage(answer.clarifying_question)}>
              {answer.clarifying_question}
            </p>
          )}
        </div>
      ) : (
        <ul className="mt-6 grid gap-5">
          {answer.claims.map((claim, i) => (
            <li key={i}>
              <p className="text-lg font-bold" {...textLanguage(claim.text)}>
                {claim.text}{" "}
                {claim.citations.map((n) => (
                  <CiteButton key={n} number={n} open={open === n} onOpen={() => onOpen(n)} />
                ))}
              </p>
              {claim.condition && (
                <p className="mt-1">
                  <span className="bg-marker px-1">Limit in the law:</span> {claim.condition}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
      {answer.tax_year_assumed && !answer.refusal && !answer.needs && (
        <p className="text-soft mt-6 text-sm">
          You didn&apos;t name a tax year, so this uses the current one, {answer.tax_year}. Name a
          year to get the law for it.
        </p>
      )}
      {answer.later_amendments.map((a) => (
        <p key={a.act_title} className="mt-3 text-sm">
          This rule was changed by {a.act_title}, from tax year {a.from_tax_year}.
        </p>
      ))}
      {children}
    </article>
  );
}

/** Comes before the answer: the law book may still print a section a court has struck down. */
function CourtRuling({ ruling }: { ruling: Answer["court_rulings"][number] }) {
  const link = "inline-flex min-h-11 items-center font-bold underline underline-offset-4";
  return (
    <section
      aria-label="Court ruling"
      className="border-ribbon mt-6 border-s-4 ps-4"
      {...textLanguage(ruling.text)}
    >
      <p className="text-ribbon text-lg font-bold">{ruling.text}</p>
      {ruling.document_id ? (
        <Link href={`/library/${ruling.document_id}?page=${ruling.page}`} className={link}>
          Read the court&apos;s order
        </Link>
      ) : (
        <a href={ruling.source_url} target="_blank" rel="noreferrer" className={link}>
          Read the court&apos;s order on FBR&apos;s website (page {ruling.page})
        </a>
      )}
    </section>
  );
}

function stampText(answer: Answer): string {
  if (answer.needs) return "One question first";
  return answer.refusal ? "No answer" : `Tax year ${answer.tax_year}`;
}
