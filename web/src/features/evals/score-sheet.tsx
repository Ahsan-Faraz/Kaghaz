import scores from "./scores.json";

const CHECKS = [
  ["found", "Found the right passage"],
  ["answered", "Answered when it should"],
  ["correct", "Fully right, among answers given"],
  ["cited", "Points to the expected passage"],
  ["refused", "Refused when the law doesn't cover it"],
] as const;

/** Measured results, copied from the evaluation reports by scripts/sync-eval-data.mjs. */
export function ScoreSheet() {
  const sets = [
    {
      ...scores.newer,
      name: `${scores.newer.questions} newer questions`,
      note: "Written later, to see how Kaghaz does on questions it wasn't built with. Many are easier.",
    },
    {
      ...scores.golden,
      name: `${scores.golden.questions} working questions`,
      note: "Used while building Kaghaz, so expect them to look a little better.",
    },
  ];
  return (
    <div className="gutter pt-8 pb-20">
      <h1 className="text-4xl sm:text-5xl">How often is it right?</h1>
      <p className="mt-4 max-w-2xl text-lg">
        We ask questions with known answers and count. The same small model that writes the answers
        judged if they are right, and a tax professional hasn&apos;t reviewed them yet.
      </p>
      <div className="mt-10 grid gap-8 lg:grid-cols-2">
        {sets.map((set) => (
          <section key={set.report} className="sheet px-5 py-8 sm:px-10">
            <h2 className="text-3xl">{set.name}</h2>
            <p className="text-soft mt-2 min-h-12">{set.note}</p>
            <dl className="mt-6 grid gap-6">
              {CHECKS.map(([key, label]) => {
                const { right, of } = set[key];
                return (
                  <div key={key} className="grid grid-cols-[1fr_auto] items-baseline gap-x-4">
                    <dt className="font-bold">{label}</dt>
                    <dd className="font-display text-2xl">
                      {right} of {of}
                    </dd>
                    <dd aria-hidden className="bg-desk col-span-2 mt-1 h-3">
                      <div
                        className="bg-carbon h-full"
                        style={{ width: `${(right / of) * 100}%` }}
                      />
                    </dd>
                  </div>
                );
              })}
            </dl>
            <p className="text-soft mt-8 text-sm wrap-anywhere">
              Model: {set.model}. Report: {set.report}
            </p>
          </section>
        ))}
      </div>
    </div>
  );
}
