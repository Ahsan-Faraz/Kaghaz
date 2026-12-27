import type { Metadata } from "next";

import { AdminHome } from "@/features/admin/admin-home";
import { MembersOnly } from "@/features/auth/members-only";

export const metadata: Metadata = { title: "Admin" };

export default function AdminHomePage() {
  return (
    <MembersOnly to="use the admin pages">
      <AdminHome />
    </MembersOnly>
  );
}
