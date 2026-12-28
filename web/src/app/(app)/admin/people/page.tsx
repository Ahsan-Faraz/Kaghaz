import type { Metadata } from "next";

import { People } from "@/features/admin/people";
import { MembersOnly } from "@/features/auth/members-only";

export const metadata: Metadata = { title: "People" };

export default function PeoplePage() {
  return (
    <MembersOnly to="manage people">
      <People />
    </MembersOnly>
  );
}
