import { CiteKey } from "@/components/ui/cite-key";
import { Stamp } from "@/components/ui/stamp";

/** An answer beside the page it came from. The page text is quoted from the Ordinance. */
export function Proof() {
  return (
    <section className="gutter bg-paper grid items-center gap-12 py-20 lg:grid-cols-[5fr_6fr]">
      <div>
        <h2 className="text-4xl sm:text-5xl">Every fact points to a printed page.</h2>
        <p className="mt-5 max-w-xl text-lg">
          Press the red number beside a fact. The official PDF opens at that page with the lines
          marked, so you can read the law yourself.
        </p>
        <p className="border-ink mt-8 max-w-xl border-t-2 pt-6 text-lg font-bold">
          Plot ya ghar bechne par advance tax 2.75% hai. <CiteKey number={1} />
        </p>
        <h3 className="mt-14 text-2xl">A second check before you see it</h3>
        <p className="mt-3 max-w-xl">
          Each sentence is compared with the lines it cites. If the law doesn&apos;t say it, the
          sentence is removed. If nothing is left, Kaghaz says so.
        </p>
      </div>
      <figure className="bg-desk relative overflow-hidden px-5 pt-10 sm:px-12 sm:pt-14">
        <div className="sheet mx-auto max-w-lg px-6 pt-8 pb-14 font-serif text-[15px] leading-relaxed sm:px-12">
          <p className="text-center">Division X</p>
          <p className="mt-2 text-center font-bold">
            Advance tax on sale or transfer of immovable property
          </p>
          <p className="mt-4">
            <mark className="bg-marker text-ink box-decoration-clone py-0.5">
              The rate of tax to be collected under section 236C shall be 2.75% of the gross amount
              of the consideration received.
            </mark>
          </p>
          <p className="mt-10 text-center">581</p>
        </div>
        <Stamp className="absolute right-6 bottom-20 bg-white/80 sm:right-14">Tax year 2027</Stamp>
        <figcaption className="text-ink py-4 text-center text-sm">
          Income Tax Ordinance, 2001, amended up to 30.06.2026
        </figcaption>
      </figure>
    </section>
  );
}
