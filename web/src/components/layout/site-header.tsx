import Link from "next/link";
import type { ReactNode } from "react";

const PAGES = [
  ["/ask", "Ask"],
  ["/notices", "Notices"],
  ["/tasks", "Tasks"],
  ["/library", "Law library"],
  ["/judgments", "Judgments"],
  ["/scores", "Test results"],
] as const;

/** `links` come after the main pages; `children` sit at the end of the row. */
export function SiteHeader({ links, children }: { links?: ReactNode; children?: ReactNode }) {
  return (
    <header className="gutter flex flex-wrap items-center gap-x-4 gap-y-1 py-3 xl:gap-x-6">
      <Link
        href="/"
        className="flex min-h-11 items-center gap-2.5 text-2xl"
        aria-label="Kaghaz, home"
      >
        <span className="font-display tracking-tight">Kaghaz</span>
        <span lang="ur" className="text-ribbon leading-none!">
          کاغذ
        </span>
      </Link>
      <nav
        aria-label="Main"
        className="order-3 -ms-2 flex w-full flex-wrap lg:order-none lg:ms-auto lg:w-auto"
      >
        {PAGES.map(([href, label]) => (
          <HeaderLink key={href} href={href}>
            {label}
          </HeaderLink>
        ))}
        {links}
      </nav>
      <div className="ms-auto lg:ms-0">{children}</div>
    </header>
  );
}

/** Header of the pages that don't need an account. */
export function PublicHeader() {
  return (
    <SiteHeader links={<HeaderLink href="/how-it-works">How it works</HeaderLink>}>
      <Link
        href="/sign-in"
        className="bg-ink text-paper flex min-h-11 items-center rounded-full px-5 font-bold"
      >
        Sign in
      </Link>
    </SiteHeader>
  );
}

export function HeaderLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link
      href={href}
      className="flex min-h-11 items-center px-1.5 text-xs font-bold underline-offset-4 hover:underline sm:text-sm xl:px-2.5 xl:text-base"
    >
      {children}
    </Link>
  );
}
