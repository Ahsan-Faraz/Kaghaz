import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { TaskDesk } from "@/features/tasks/task-desk";

export const metadata: Metadata = { title: "Tasks" };

export default function TasksPage() {
  return (
    <MembersOnly to="give Kaghaz a task">
      <TaskDesk />
    </MembersOnly>
  );
}
