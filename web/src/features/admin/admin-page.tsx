import Link from "next/link";
import type { ReactNode } from "react";

type Props = { title: string; intro: string; error: Error | null; children: ReactNode };

/** The frame of an admin page, with the reason in place of its content if nothing can be shown. */
export function AdminPage({ title, intro, error, children }: Props) {
  return (
    <div className="gutter mx-auto w-full max-w-5xl pt-6 pb-20">
      <Link
        href="/admin"
        className="inline-flex min-h-11 items-center underline underline-offset-4"
      >
        Admin
      </Link>
      <h1 className="mt-2 text-4xl sm:text-5xl">{title}</h1>
      <p className="mt-4 max-w-2xl text-lg">{intro}</p>
      {error ? (
        <p role="alert" className="text-ribbon mt-8 font-bold">
          {error.message}
        </p>
      ) : (
        children
      )}
    </div>
  );
}
