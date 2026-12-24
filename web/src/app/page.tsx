import { PublicHeader } from "@/components/layout/site-header";
import { Typewriter } from "@/features/landing/typewriter";

/** One screen: nothing to scroll unless the text is enlarged. The rest is on /how-it-works. */
export default function HomePage() {
  return (
    <div className="flex min-h-svh flex-col">
      <PublicHeader />
      <main className="gutter grid flex-1 content-between items-center gap-x-10 gap-y-3 lg:grid-cols-[4fr_5fr] lg:content-center">
        <Typewriter>
          <h1 className="text-3xl sm:text-5xl xl:text-6xl">
            Ask Pakistan&apos;s tax law. Get the page.
          </h1>
          <p className="mt-5 hidden text-lg lg:block">
            Type a question in English, Urdu or Roman Urdu. Kaghaz answers from the official law for
            your tax year and shows you the lines it read.
          </p>
          <p lang="ur" dir="rtl" className="mt-2 hidden w-fit text-2xl lg:block">
            اردو میں پوچھیں، قانون کا صفحہ دیکھیں۔
          </p>
        </Typewriter>
      </main>
      <footer className="gutter max-lg:bg-ink max-lg:text-paper pt-2 pb-3 text-xs sm:text-sm">
        General information only. Not legal or tax advice. Verify with a qualified tax advisor.
      </footer>
    </div>
  );
}
