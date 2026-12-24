import Link from "next/link";
import type { ReactNode } from "react";

const PAGES = [
  ["/ask", "Ask"],
  ["/library", "Law library"],
  ["/scores", "Test results"],
] as const;

/** `links` come after the main pages; `children` sit at the end of the row. */
export function SiteHeader({ links, children }: { links?: ReactNode; children?: ReactNode }) {
  return (
    <header className="gutter flex flex-wrap items-center gap-x-6 gap-y-1 py-3">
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
        className="order-3 -ms-2 flex w-full flex-wrap sm:order-none sm:ms-auto sm:w-auto"
      >
        {PAGES.map(([href, label]) => (
          <HeaderLink key={href} href={href}>
            {label}
          </HeaderLink>
        ))}
        {links}
      </nav>
      <div className="ms-auto sm:ms-0">{children}</div>
    </header>
  );
}

export function HeaderLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link
      href={href}
      className="flex min-h-11 items-center px-2 font-bold underline-offset-4 hover:underline sm:px-3"
    >
      {children}
    </Link>
  );
}
