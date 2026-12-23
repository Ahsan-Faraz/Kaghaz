"use client";

import Link from "next/link";
import type { ReactNode } from "react";

import { useSession } from "@/lib/auth/use-session";

/** Shows its content to signed-in people. The API enforces this; here it only explains it. */
export function MembersOnly({ to, children }: { to: string; children: ReactNode }) {
  const session = useSession();
  if (session === "in") return children;
  if (session === "checking")
    return (
      <p role="status" className="gutter py-20">
        Checking your session…
      </p>
    );
  return (
    <div className="gutter py-16">
      <h1 className="text-4xl sm:text-5xl">Sign in to {to}</h1>
      <p className="mt-4 max-w-xl text-lg">
        If you&apos;ve typed a question, it&apos;s kept in this tab while you sign in.
      </p>
      <Link
        href="/sign-in"
        className="bg-carbon text-paper mt-6 inline-flex min-h-12 items-center rounded-full px-6 font-bold"
      >
        Sign in or open an account
      </Link>
    </div>
  );
}
