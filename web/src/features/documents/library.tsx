"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";

import { firstTaxYear, groupByLaw } from "./editions";
import { lawQuery } from "./queries";

/** The law corpus as a drawer of index cards: one card per law, one tab per edition. */
export function Library() {
  const { data, error } = useQuery(lawQuery);
  return (
    <div className="gutter pt-8 pb-20">
      <h1 className="text-4xl sm:text-5xl">Law library</h1>
      <p className="mt-4 max-w-2xl text-lg">
        The official documents Kaghaz answers from. Pick a tax year to read the law as it stood
        then.
      </p>
      {error && (
        <p role="alert" className="text-ribbon mt-8 font-bold">
          {error.message}
        </p>
      )}
      {!data && !error && (
        <p role="status" className="mt-8">
          Opening the drawer…
        </p>
      )}
      {data && (
        <ul className="mt-12 grid gap-x-8 gap-y-14 lg:grid-cols-2">
          {groupByLaw(data).map(({ name, editions }) => (
            <li key={name} className="flex flex-col">
              <div className="flex gap-1 ps-3">
                {editions.map((e) => (
                  <Link
                    key={e.id}
                    href={`/library/${e.id}`}
                    aria-label={`${name}, tax year ${firstTaxYear(e) ?? "not set"}`}
                    className="bg-carbon text-paper hover:bg-ribbon flex min-h-11 min-w-0 flex-1 items-center justify-center rounded-t-lg px-1 font-bold sm:max-w-24"
                  >
                    {firstTaxYear(e) ?? "Open"}
                  </Link>
                ))}
              </div>
              <div className="sheet flex-1 px-5 pt-6 pb-7 sm:px-8">
                <h2 className="text-2xl">{name}</h2>
                <p className="border-ribbon text-soft mt-4 border-t pt-3 text-sm">
                  {editions.length > 1 ? `${editions.length} editions. Newest: ` : ""}
                  {editions[0]!.page_count} pages
                  {editions[0]!.source_version
                    ? `, ${editions[0]!.source_version.toLowerCase()}`
                    : ""}
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
