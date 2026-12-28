import type { Metadata } from "next";

import { Activity } from "@/features/admin/activity";
import { MembersOnly } from "@/features/auth/members-only";

export const metadata: Metadata = { title: "Activity" };

export default function ActivityPage() {
  return (
    <MembersOnly to="see the activity log">
      <Activity />
    </MembersOnly>
  );
}
