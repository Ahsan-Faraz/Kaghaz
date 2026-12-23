import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { AskDesk } from "@/features/chat/ask-desk";

export const metadata: Metadata = { title: "Ask" };

export default function AskPage() {
  return (
    <MembersOnly to="ask a question">
      <AskDesk />
    </MembersOnly>
  );
}
