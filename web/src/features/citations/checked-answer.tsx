import type { ReactNode } from "react";

import { CiteButton } from "@/components/ui/cite-key";
import type { Answer } from "@/lib/api/client";
import { textLanguage } from "@/lib/text";

import { CourtRuling } from "./court-ruling";

type Checked = Pick<
  Answer,
  | "claims"
  | "refusal"
  | "clarifying_question"
  | "tax_year"
  | "tax_year_assumed"
  | "later_amendments"
  | "court_rulings"
>;

type Props = {
  answer: Checked;
  open: number | null;
  onOpen: (source: number) => void;
  /** Shown in place of the answer, when a question has to be asked first. */
  instead?: ReactNode;
};

const REFUSALS: Record<NonNullable<Answer["refusal"]>, string> = {
  nothing_relevant: "Nothing in the law library matches this question.",
  not_in_sources: "The passages found don't answer this question.",
  not_supported: "A draft answer didn't match the law it cited, so it was thrown away.",
  no_law_for_year: "The law library has no edition for that tax year.",
};

/** Checked claims with their sources, or why there is no answer. Court rulings come first. */
export function CheckedAnswer({ answer, open, onOpen, instead }: Props) {
  return (
    <>
      {answer.court_rulings.map((ruling) => (
        <CourtRuling key={ruling.source_url} ruling={ruling} />
      ))}
      {instead ??
        (answer.refusal ? (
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
        ))}
      {answer.tax_year_assumed && !answer.refusal && !instead && (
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
    </>
  );
}
