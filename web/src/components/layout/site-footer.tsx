import Link from "next/link";

export function SiteFooter() {
  return (
    <footer className="bg-ink text-paper gutter grid gap-8 py-14 md:grid-cols-[1fr_auto] md:items-end">
      <div>
        <p lang="ur" dir="rtl" className="w-fit text-7xl leading-[1.5]!">
          کاغذ
        </p>
        <p className="max-w-xl">
          General information only. Not legal or tax advice. Verify with a qualified tax advisor.
          Kaghaz is an independent project and isn&apos;t connected to the FBR.
        </p>
      </div>
      <nav aria-label="Footer" className="flex flex-wrap gap-x-6">
        {[
          ["/how-it-works", "How it works"],
          ["/ask", "Ask a question"],
          ["/library", "Law library"],
          ["/scores", "Test results"],
          ["https://github.com/Ahsan-Faraz/Kaghaz", "Code on GitHub"],
        ].map(([href, label]) => (
          <Link
            key={href}
            href={href!}
            className="flex min-h-11 items-center underline underline-offset-4"
          >
            {label}
          </Link>
        ))}
      </nav>
    </footer>
  );
}
