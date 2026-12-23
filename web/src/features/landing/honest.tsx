import Link from "next/link";

import scores from "@/features/evals/scores.json";

/** Measured results, taken from the evaluation report. */
export function Honest() {
  const { found, figures, refused, questions } = scores.newer;
  const facts = [
    [found, "questions where it found the right passage"],
    [figures, "answers with the right figures"],
    [refused, "off-topic questions it refused"],
  ] as const;
  return (
    <section className="gutter bg-enamel py-20 text-white">
      <h2 className="max-w-3xl text-4xl sm:text-5xl">
        It still makes mistakes, and we count them.
      </h2>
      <dl className="mt-12 grid gap-10 sm:grid-cols-3">
        {facts.map(([score, label]) => (
          <div
            key={label}
            className="flex flex-col-reverse justify-end border-t-4 border-white pt-4"
          >
            <dt className="max-w-60 text-lg font-bold">{label}</dt>
            <dd className="font-display text-6xl tracking-tighter sm:text-7xl">
              {score.right}
              <span className="ms-3 text-3xl">of {score.of}</span>
            </dd>
          </div>
        ))}
      </dl>
      <p className="mt-12 max-w-2xl text-lg">
        From a test of {questions} questions. A tax professional hasn&apos;t reviewed them yet, so
        check the page before you act on any answer.
      </p>
      <Link
        href="/scores"
        className="text-ink bg-paper mt-6 inline-flex min-h-12 items-center rounded-full px-6 font-bold"
      >
        See all test results
      </Link>
    </section>
  );
}
