import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { JudgmentDesk } from "@/features/judgments/judgment-desk";

export const metadata: Metadata = { title: "Court judgments" };

export default function JudgmentsPage() {
  return (
    <MembersOnly to="search court judgments">
      <JudgmentDesk />
    </MembersOnly>
  );
}
