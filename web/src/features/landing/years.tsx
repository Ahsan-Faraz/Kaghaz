/** Section 236C, First Schedule, Part IV, Division X: read from each edition in the law library. */
const PRICE = 40_000_000; // Rs. 4 crore
const EDITIONS = [
  { year: 2023, percent: 2, page: 522, upTo: "30.06.2022" },
  { year: 2024, percent: 3, page: 534, upTo: "30.06.2023" },
  { year: 2025, percent: 3, page: 552, upTo: "30.06.2024" },
  { year: 2026, percent: 4.5, page: 562, upTo: "31.07.2025" },
  { year: 2027, percent: 2.75, page: 581, upTo: "30.06.2026" },
];

export function Years() {
  return (
    <section className="gutter bg-carbon text-paper pt-20">
      <h2 className="max-w-5xl text-4xl sm:text-5xl">
        The same Rs. 4 crore plot. The answer depends on the year.
      </h2>
      <p className="mt-5 max-w-3xl text-lg">
        Tax law changes every July. Kaghaz keeps five editions apart and answers from the one in
        force for your tax year. This is the seller&apos;s advance tax under section 236C in each of
        them.
      </p>
      <ol className="mt-12 grid grid-cols-5 items-end gap-1.5 sm:gap-5">
        {EDITIONS.map((e) => (
          <li
            key={e.year}
            className="sheet text-ink px-1.5 pt-3 sm:px-5 sm:pt-5"
            style={{ height: `${7 + e.percent * 4.2}rem` }}
          >
            <p className="font-display text-base tracking-tighter min-[430px]:text-xl sm:text-5xl">
              {e.percent}%
            </p>
            <p className="mt-1 text-xs font-bold sm:text-base">
              Rs. {(PRICE * e.percent) / 100 / 100_000} lakh
            </p>
            <p className="text-soft mt-3 hidden text-sm md:block">
              Page {e.page}, edition up to {e.upTo}
            </p>
          </li>
        ))}
      </ol>
      <ol
        aria-hidden
        className="bg-ink -mx-[max(5vw,1rem)] grid grid-cols-5 gap-1.5 px-[max(5vw,1rem)] py-4 text-xs font-bold sm:gap-5 sm:text-base"
      >
        {EDITIONS.map((e) => (
          <li key={e.year} className="sm:px-5">
            <span className="hidden sm:inline">Tax year </span>
            {e.year}
          </li>
        ))}
      </ol>
      <p className="bg-ink -mx-[max(5vw,1rem)] px-[max(5vw,1rem)] pb-6 text-sm">
        Rates from the section&apos;s own table. Other rates can apply to people who aren&apos;t on
        the active taxpayers list.
      </p>
    </section>
  );
}
