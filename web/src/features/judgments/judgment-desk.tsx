"use client";

import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { PagePanel } from "@/features/citations/page-panel";
import { meQuery } from "@/features/mistakes/queries";
import type { Judgment, JudgmentPassage } from "@/lib/api/client";
import { cn } from "@/lib/utils";

import { AddCase } from "./add-case";
import { CaseCard } from "./case-card";
import { EVERYTHING, judgmentsQuery, type Search } from "./queries";
import { COURTS, TOPICS } from "./words";

const field = "border-ink bg-paper mt-1 block min-h-11 w-full border-b-2 px-1 font-normal";

/** Search over court judgments, with the matching paragraph marked on its page. */
export function JudgmentDesk() {
  const [search, setSearch] = useState(EVERYTHING);
  const [open, setOpen] = useState<{ judgment: Judgment; passage: JudgmentPassage } | null>(null);
  const { data: me } = useQuery(meQuery);
  const { data, error, isFetchingNextPage, hasNextPage, fetchNextPage } = useInfiniteQuery(
    judgmentsQuery(search),
  );
  const canAdd = me !== undefined && me.role !== "viewer";
  const found = data?.pages.flatMap((page) => page.items) ?? [];
  const run = (form: FormData) => {
    const text = (name: string) => String(form.get(name) ?? "").trim();
    setOpen(null);
    setSearch({
      q: text("q"),
      court: text("court") as Search["court"],
      topic: text("topic") as Search["topic"],
      section: text("section"),
      scope: text("scope") as Search["scope"],
    });
  };
  return (
    <div className={cn(open && "lg:grid lg:grid-cols-2")}>
      <div className="gutter min-w-0 pt-8 pb-20">
        <h1 className="text-4xl sm:text-5xl">Court judgments</h1>
        <p className="mt-4 max-w-2xl text-lg">
          Find what the courts decided. You read the court&apos;s own words, not a summary. A later
          case may have changed the law, so check before you rely on one.
        </p>
        <form
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            run(new FormData(e.currentTarget));
          }}
          className="mt-8 grid max-w-5xl gap-5 sm:grid-cols-2"
        >
          <label className="font-bold sm:col-span-2">
            What is the case about?
            <input
              name="q"
              maxLength={300}
              placeholder="bank account attached before the appeal was decided"
              className={cn(field, "text-lg")}
            />
          </label>
          <label className="font-bold">
            Section
            <input name="section" maxLength={20} placeholder="122(9)" className={field} />
          </label>
          <label className="font-bold">
            Topic
            <select name="topic" className={field}>
              <option value="">Any topic</option>
              <Options of={TOPICS} />
            </select>
          </label>
          <label className="font-bold">
            Court
            <select name="court" className={field}>
              <option value="">Any court</option>
              <Options of={COURTS} />
            </select>
          </label>
          <label className="font-bold">
            Whose cases
            <select name="scope" className={field}>
              <option value="all">Published and your firm&apos;s</option>
              <option value="published">Published only</option>
              <option value="own">Your firm&apos;s only</option>
            </select>
          </label>
          <button
            type="submit"
            className="bg-ribbon min-h-11 justify-self-start rounded-full px-8 font-bold text-white"
          >
            Search
          </button>
        </form>
        {canAdd && <AddCase />}
        {error && (
          <p role="alert" className="text-ribbon mt-10 font-bold">
            {error.message}
          </p>
        )}
        {!data && !error && (
          <p role="status" className="mt-10">
            Looking through the judgments…
          </p>
        )}
        {data && (
          <>
            <p role="status" className="mt-10 font-bold">
              {found.length === 0
                ? search === EVERYTHING
                  ? "There are no judgments here yet."
                  : "No judgment matches. Try fewer filters."
                : search.q
                  ? "Best matches first"
                  : "Newest first"}
            </p>
            <ul className="mt-4 grid gap-6">
              {found.map((judgment) => (
                <li key={judgment.document_id}>
                  <CaseCard
                    judgment={judgment}
                    canCorrect={canAdd}
                    openPassage={open?.passage.passage_id ?? null}
                    onOpen={(passage) => setOpen({ judgment, passage })}
                  />
                </li>
              ))}
            </ul>
            {hasNextPage && (
              <button
                type="button"
                disabled={isFetchingNextPage}
                onClick={() => fetchNextPage()}
                className="border-ink mt-8 min-h-11 rounded-full border-2 px-6 font-bold disabled:opacity-60"
              >
                {isFetchingNextPage ? "Loading…" : "Show more"}
              </button>
            )}
          </>
        )}
      </div>
      {open && (
        <PagePanel
          key={open.passage.passage_id}
          label="Page of the judgment"
          heading={open.passage.paragraph ? `Paragraph ${open.passage.paragraph}` : "The passage"}
          title={open.judgment.title}
          documentId={open.judgment.document_id}
          pageStart={open.passage.page_start}
          pageEnd={open.passage.page_end}
          boxes={open.passage.line_boxes}
          onClose={() => setOpen(null)}
        />
      )}
    </div>
  );
}

function Options({ of }: { of: Record<string, string> }) {
  return Object.entries(of).map(([value, label]) => (
    <option key={value} value={value}>
      {label}
    </option>
  ));
}
