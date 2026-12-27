"use client";

import { useQuery } from "@tanstack/react-query";

import { HeaderLink } from "@/components/layout/site-header";
import { meQuery } from "@/lib/auth/me";
import { useSession } from "@/lib/auth/use-session";

import { heldQuery } from "./queries";

/** The API decides who may review; this only hides a link that would lead nowhere. */
export function AdminLink() {
  const signedIn = useSession() === "in";
  const { data: me } = useQuery({ ...meQuery, enabled: signedIn });
  const isAdmin = signedIn && me?.role === "admin";
  const { data: held } = useQuery({ ...heldQuery, enabled: isAdmin });
  if (!isAdmin) return null;
  return (
    <HeaderLink href="/admin">
      Admin
      {held && held.length > 0 && (
        <span className="bg-ribbon ms-1.5 rounded-full px-2 text-white">
          {held.length}
          <span className="sr-only"> files held</span>
        </span>
      )}
    </HeaderLink>
  );
}
