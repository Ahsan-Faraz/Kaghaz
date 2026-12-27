import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { NoticeDesk } from "@/features/notices/notice-desk";

export const metadata: Metadata = { title: "Notices" };

export default function NoticesPage() {
  return (
    <MembersOnly to="read your tax notices">
      <NoticeDesk />
    </MembersOnly>
  );
}
