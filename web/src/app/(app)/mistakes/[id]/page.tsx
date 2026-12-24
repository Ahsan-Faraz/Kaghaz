import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { ReportReview } from "@/features/mistakes/report-review";

export const metadata: Metadata = { title: "Review a mistake" };

export default async function MistakePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <MembersOnly to="review mistakes">
      <ReportReview id={id} />
    </MembersOnly>
  );
}
