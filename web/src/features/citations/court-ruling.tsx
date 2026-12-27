import Link from "next/link";

import type { Ruling } from "@/lib/api/client";
import { textLanguage } from "@/lib/text";

/** Comes first: the law book may still print a section a court has struck down. */
export function CourtRuling({ ruling }: { ruling: Ruling }) {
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
