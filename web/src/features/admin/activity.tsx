"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";

import type { AuditEntry } from "@/lib/api/client";
import { dayOf, timeOf } from "@/lib/text";

import { AdminPage } from "./admin-page";
import { activityQuery, keysQuery, peopleQuery } from "./queries";
import { describeEntry } from "./words";

/** Who did what, newest first. Nobody can change or delete these entries in Kaghaz. */
export function Activity() {
  const log = useInfiniteQuery(activityQuery);
  const { data: people } = useQuery(peopleQuery);
  const { data: keys } = useQuery(keysQuery);
  const names = new Map([
    ...(people?.items ?? []).map(({ id, email }) => [id, email] as const),
    ...(keys?.items ?? []).map(({ id, name }) => [id, `“${name}”`] as const),
  ]);
  const days = Map.groupBy(log.data?.pages.flatMap((page) => page.items) ?? [], ({ created_at }) =>
    dayOf(created_at),
  );
  return (
    <AdminPage
      title="Activity"
      intro="Who did what in your firm, in Pakistan time. Entries can't be changed or deleted here."
      error={log.data ? null : log.error}
    >
      {log.isPending && (
        <p role="status" className="mt-8">
          Fetching the log…
        </p>
      )}
      {[...days].map(([day, entries]) => (
        <section key={day} aria-label={day} className="mt-8">
          <h2 className="text-2xl">{day}</h2>
          <ul className="sheet divide-ink/15 mt-3 divide-y px-5 sm:px-8">
            {entries.map((entry) => (
              <Row key={entry.id} entry={entry} names={names} />
            ))}
          </ul>
        </section>
      ))}
      {log.hasNextPage && (
        <button
          type="button"
          disabled={log.isFetchingNextPage}
          onClick={() => void log.fetchNextPage()}
          className="border-ink mt-8 min-h-11 rounded-full border-2 px-6 font-bold disabled:opacity-60"
        >
          {log.isFetchingNextPage ? "Fetching…" : "Show older entries"}
        </button>
      )}
      {log.isFetchNextPageError && (
        <p role="alert" className="text-ribbon mt-3 font-bold">
          {log.error?.message}
        </p>
      )}
    </AdminPage>
  );
}

function Row({ entry, names }: { entry: AuditEntry; names: ReadonlyMap<string, string> }) {
  const who = entry.user_email ?? (entry.action === "notice.read_by_key" ? "A program" : "Unknown");
  return (
    <li className="grid gap-x-6 py-3 sm:grid-cols-[4rem_1fr]">
      <time dateTime={entry.created_at} className="text-soft tabular-nums">
        {timeOf(entry.created_at)}
      </time>
      <p className="min-w-0 [overflow-wrap:anywhere]">
        <span className="font-bold">{describeEntry(entry, names)}</span>
        <span className="text-soft block text-sm">{who}</span>
      </p>
    </li>
  );
}
