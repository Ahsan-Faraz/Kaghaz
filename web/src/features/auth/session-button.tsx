"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";

import { endSession } from "@/lib/auth/session";
import { useSession } from "@/lib/auth/use-session";

const LOOK = "bg-ink text-paper flex min-h-11 items-center rounded-full px-5 font-bold";

export function SessionButton() {
  const session = useSession();
  const cache = useQueryClient();
  if (session === "checking") return <span className={`${LOOK} invisible`}>Sign in</span>;
  if (session === "out")
    return (
      <Link href="/sign-in" className={LOOK}>
        Sign in
      </Link>
    );
  return (
    <button
      type="button"
      className={LOOK}
      onClick={() => void endSession().then(() => cache.clear())}
    >
      Sign out
    </button>
  );
}
