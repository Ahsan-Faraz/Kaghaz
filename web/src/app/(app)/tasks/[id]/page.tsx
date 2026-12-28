import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { TaskView } from "@/features/tasks/task-view";

export const metadata: Metadata = { title: "Your task" };

export default async function TaskPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <MembersOnly to="see your tasks">
      <TaskView id={id} />
    </MembersOnly>
  );
}
