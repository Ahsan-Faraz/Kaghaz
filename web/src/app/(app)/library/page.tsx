import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { Library } from "@/features/documents/library";

export const metadata: Metadata = { title: "Law library" };

export default function LibraryPage() {
  return (
    <MembersOnly to="read the law library">
      <Library />
    </MembersOnly>
  );
}
