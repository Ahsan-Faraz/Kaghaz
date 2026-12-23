import Link from "next/link";

import { SiteFooter } from "@/components/layout/site-footer";
import { SiteHeader } from "@/components/layout/site-header";
import { Honest } from "@/features/landing/honest";
import { Proof } from "@/features/landing/proof";
import { Typewriter } from "@/features/landing/typewriter";
import { Years } from "@/features/landing/years";

export default function HomePage() {
  return (
    <>
      <SiteHeader>
        <Link
          href="/sign-in"
          className="bg-ink text-paper flex min-h-11 items-center rounded-full px-5 font-bold"
        >
          Sign in
        </Link>
      </SiteHeader>
      <main>
        <section className="gutter grid items-center gap-x-10 gap-y-8 pt-6 pb-14 xl:grid-cols-[4fr_6fr]">
          <div className="max-w-2xl">
            <h1 className="text-5xl sm:text-6xl xl:text-7xl">
              Ask Pakistan&apos;s tax law. Get the page.
            </h1>
            <p className="mt-5 max-w-xl text-lg">
              Type a question in English, Urdu or Roman Urdu. Kaghaz answers from the official law
              for your tax year and shows you the lines it read.
            </p>
            <p lang="ur" dir="rtl" className="mt-3 w-fit text-2xl">
              اردو میں پوچھیں، قانون کا صفحہ دیکھیں۔
            </p>
          </div>
          <Typewriter />
        </section>
        <Years />
        <Proof />
        <Honest />
      </main>
      <SiteFooter />
    </>
  );
}
