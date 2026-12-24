"use client";

import { useQuery } from "@tanstack/react-query";

import { HeaderLink } from "@/components/layout/site-header";
import { useSession } from "@/lib/auth/use-session";

import { meQuery } from "./queries";

/** The API decides who may review; this only hides a link that would lead nowhere. */
export function ReviewLink() {
  const signedIn = useSession() === "in";
  const { data: me } = useQuery({ ...meQuery, enabled: signedIn });
  return signedIn && me?.role === "admin" ? (
    <HeaderLink href="/mistakes">Mistakes</HeaderLink>
  ) : null;
}
