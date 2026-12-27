"use client";

import Link from "next/link";
import { useState } from "react";

import type { Judgment, JudgmentPassage } from "@/lib/api/client";
import { longDate } from "@/lib/text";

import { FactsForm } from "./facts-form";
import { COURTS, mainSections, TOPICS } from "./words";

type Props = {
  judgment: Judgment;
  canCorrect: boolean;
  openPassage: string | null;
  onOpen: (passage: JudgmentPassage) => void;
};

/** One judgment: its facts, and the paragraphs that match in the court's own words. */
export function CaseCard({ judgment, canCorrect, openPassage, onOpen }: Props) {
  const [correcting, setCorrecting] = useState(false);
  const sections = mainSections(judgment.sections);
  const facts = [
    judgment.court ? COURTS[judgment.court] : "Court not found in the file",
    judgment.case_no,
    judgment.decided_on ? longDate(judgment.decided_on) : "date not printed",
  ];
  return (
    <article className="sheet px-5 py-6 sm:px-8">
      {!judgment.is_published && (
        <p className="text-carbon mb-2 text-sm font-bold">Your firm&apos;s case file</p>
      )}
      <h2 className="text-2xl">
        <Link
          href={`/library/${judgment.document_id}?page=${judgment.first_page}`}
          className="underline-offset-4 hover:underline"
        >
          {judgment.title}
        </Link>
      </h2>
      <p className="mt-2">{facts.filter(Boolean).join(", ")}</p>
      {judgment.note && (
        <p className="border-ribbon text-ribbon mt-3 border-s-4 ps-3 font-bold">{judgment.note}</p>
      )}
      <dl className="text-soft mt-3 text-sm">
        {judgment.topics.length > 0 && (
          <div>
            <dt className="inline font-bold">About: </dt>
            <dd className="inline">{judgment.topics.map((t) => TOPICS[t]).join("; ")}</dd>
          </div>
        )}
        {sections && (
          <div>
            <dt className="inline font-bold">Sections named most: </dt>
            <dd className="inline">{sections}</dd>
          </div>
        )}
      </dl>
      {judgment.passages.length > 0 && (
        <ul className="border-ink/20 mt-4 grid gap-3 border-t pt-4">
          {judgment.passages.map((p) => (
            <li key={p.passage_id}>
              <p className="line-clamp-5">{p.text}</p>
              <button
                type="button"
                aria-pressed={openPassage === p.passage_id}
                onClick={() => onOpen(p)}
                className="aria-pressed:bg-marker min-h-11 font-bold underline underline-offset-4"
              >
                {p.paragraph ? `Paragraph ${p.paragraph}, page` : "Page"} {p.page_start}: see it on
                the page
              </button>
            </li>
          ))}
        </ul>
      )}
      {!judgment.is_published && canCorrect && (
        <div className="border-ink/20 mt-4 border-t pt-3">
          {!judgment.facts_checked && (
            <p className="text-sm">
              Kaghaz read the court, number, date and topics by itself. Check them.
            </p>
          )}
          <button
            type="button"
            aria-expanded={correcting}
            onClick={() => setCorrecting(!correcting)}
            className="min-h-11 font-bold underline underline-offset-4"
          >
            {correcting ? "Close without saving" : "Correct these details"}
          </button>
          {correcting && <FactsForm judgment={judgment} onSaved={() => setCorrecting(false)} />}
        </div>
      )}
    </article>
  );
}
