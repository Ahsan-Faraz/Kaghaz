import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { NoticeView } from "@/features/notices/notice-view";

export const metadata: Metadata = { title: "Your notice" };

export default async function NoticePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <MembersOnly to="read your tax notices">
      <NoticeView id={id} />
    </MembersOnly>
  );
}
