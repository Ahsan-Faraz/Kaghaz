import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { ReportList } from "@/features/mistakes/report-list";

export const metadata: Metadata = { title: "Mistakes" };

export default function MistakesPage() {
  return (
    <MembersOnly to="review mistakes">
      <ReportList />
    </MembersOnly>
  );
}
