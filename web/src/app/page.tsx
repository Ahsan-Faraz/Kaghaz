import { PublicHeader } from "@/components/layout/site-header";
import { Typewriter } from "@/features/landing/typewriter";

/** One screen: nothing to scroll unless the text is enlarged. The rest is on /how-it-works. */
export default function HomePage() {
  return (
    <div className="flex min-h-svh flex-col">
      <PublicHeader />
      <main className="gutter wide:grid-cols-[4fr_5fr] wide:content-center grid flex-1 content-between items-center gap-x-10 gap-y-3">
        <Typewriter>
          <h1 className="wide:text-4xl wide:lg:text-5xl wide:xl:text-6xl text-3xl sm:text-5xl">
            Ask Pakistan&apos;s tax law. Get the page.
          </h1>
          <p className="wide:block mt-5 hidden xl:text-lg">
            Type a question in English, Urdu or Roman Urdu. Kaghaz answers from the official law for
            your tax year and shows you the lines it read.
          </p>
          <p lang="ur" dir="rtl" className="wide:block mt-2 hidden w-fit text-2xl">
            اردو میں پوچھیں، قانون کا صفحہ دیکھیں۔
          </p>
        </Typewriter>
      </main>
      <footer className="gutter bg-ink text-paper wide:bg-transparent wide:text-ink pt-2 pb-3 text-xs sm:text-sm">
        General information only. Not legal or tax advice. Verify with a qualified tax advisor.
      </footer>
    </div>
  );
}
