import type { ReactNode } from "react";

import { CiteButton } from "@/components/ui/cite-key";
import { Stamp } from "@/components/ui/stamp";
import { CourtRuling } from "@/features/citations/court-ruling";
import type { Notice, NoticeContent } from "@/lib/api/client";
import { longDate, textLanguage } from "@/lib/text";
import { cn } from "@/lib/utils";

import { FIELDS, LAWS, RISKS, rupees, timeLeft, TYPES } from "./words";

type Props = {
  notice: Notice;
  content: NoticeContent;
  open: number | null;
  onOpen: (source: NoticeContent["sources"][number]) => void;
};

/** What the notice says: the deadline first, then what to do, then the law behind it. */
export function NoticeSheet({ notice, content, open, onOpen }: Props) {
  const { fields } = content;
  const days = notice.days_left ?? null;
  const facts: [string, ReactNode][] = [
    ["Amount", fields.amount_demanded_pkr ? rupees(fields.amount_demanded_pkr) : "None named"],
    ["Tax year", fields.tax_year ?? "Not named"],
    ["Sections named", fields.section_invoked.join(", ") || "None"],
    ["Law", LAWS[fields.law]],
    ["Date of the notice", fields.issue_date ? longDate(fields.issue_date) : "Not found"],
    ["Sent by", fields.issuing_office ?? "Not found"],
  ];
  const doubts = [...new Set(fields.not_confirmed.map((f) => FIELDS[f] ?? "a detail"))];
  return (
    <article className="sheet mt-2 px-5 py-8 sm:px-10">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <h1 className="max-w-xl text-3xl sm:text-4xl">{TYPES[fields.notice_type]}</h1>
        {notice.risk_level && (
          <Stamp className={notice.risk_level === "high" ? "" : "text-carbon border-carbon"}>
            {RISKS[notice.risk_level]}
          </Stamp>
        )}
      </div>
      {notice.court_rulings.map((ruling) => (
        <CourtRuling key={ruling.source_url} ruling={ruling} />
      ))}
      <section aria-label="Deadline" className="mt-8">
        {days === null || !fields.deadline ? (
          <p className="text-lg font-bold">
            No deadline was found. Look for one on the notice itself.
          </p>
        ) : (
          <>
            <p className={cn("font-display text-5xl sm:text-6xl", days <= 7 && "text-ribbon")}>
              {timeLeft(days)}
            </p>
            <p className="mt-2 text-lg">Deadline: {longDate(fields.deadline)}</p>
            {fields.deadline_counted && (
              <p className="mt-1 max-w-xl text-sm">
                Counted from the date of the notice. The law may count from the day you received it,
                so check with your advisor.
              </p>
            )}
          </>
        )}
      </section>
      <List title="What it asks you to do" items={fields.required_actions} />
      <List title="Documents it asks for" items={fields.documents_requested} />
      <dl className="border-ink/20 mt-8 grid gap-x-8 gap-y-4 border-t pt-6 sm:grid-cols-2">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt className="text-soft text-sm">{name}</dt>
            <dd className="font-bold">{value}</dd>
          </div>
        ))}
      </dl>
      {doubts.length > 0 && (
        <p className="mt-6">
          <span className="bg-marker px-1">Check on the notice:</span> Kaghaz wasn&apos;t sure about{" "}
          {doubts.join(", ")}, so it left that out or it may be incomplete.
        </p>
      )}
      {content.truncated && (
        <p className="mt-6">
          <span className="bg-marker px-1">Long notice:</span> only the first part was read. Read
          the rest yourself.
        </p>
      )}
      <section aria-labelledby="meaning" className="border-ink/20 mt-8 border-t pt-6">
        <h2 id="meaning" className="text-2xl">
          What it means
        </h2>
        {content.explanation.length === 0 && (
          <p className="mt-4">
            No explanation passed the check against the notice and the law, so none is shown.
          </p>
        )}
        <ul className="mt-4 grid gap-5">
          {content.explanation.map((claim, i) => (
            <li key={i}>
              <p className="text-lg" {...textLanguage(claim.text)}>
                {claim.text}{" "}
                {content.sources
                  .filter((source) => claim.citations.includes(source.number))
                  .map((source) => (
                    <CiteButton
                      key={source.number}
                      number={source.number}
                      open={open === source.number}
                      onOpen={() => onOpen(source)}
                    />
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
        {content.explanation.length > 0 && (
          <p className="text-soft mt-6 text-sm">
            Uses the law of tax year {content.law_tax_year}, in force when the notice was written.
          </p>
        )}
      </section>
    </article>
  );
}

function List({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <section className="mt-8">
      <h2 className="text-2xl">{title}</h2>
      <ul className="marker:text-ribbon mt-3 grid list-disc gap-2 ps-5 text-lg">
        {items.map((item) => (
          <li key={item} {...textLanguage(item)}>
            {item}
          </li>
        ))}
      </ul>
    </section>
  );
}
