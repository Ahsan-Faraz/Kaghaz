import type { Metadata } from "next";

import { Keys } from "@/features/admin/keys";
import { MembersOnly } from "@/features/auth/members-only";

export const metadata: Metadata = { title: "Keys" };

export default function KeysPage() {
  return (
    <MembersOnly to="manage keys">
      <Keys />
    </MembersOnly>
  );
}
