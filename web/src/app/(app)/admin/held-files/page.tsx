import type { Metadata } from "next";

import { HeldFiles } from "@/features/admin/held-files";
import { MembersOnly } from "@/features/auth/members-only";

export const metadata: Metadata = { title: "Held files" };

export default function HeldFilesPage() {
  return (
    <MembersOnly to="review held files">
      <HeldFiles />
    </MembersOnly>
  );
}
