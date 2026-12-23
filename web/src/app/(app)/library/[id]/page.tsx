import type { Metadata } from "next";

import { MembersOnly } from "@/features/auth/members-only";
import { Reader } from "@/features/documents/reader";

export const metadata: Metadata = { title: "Read the law" };

type Props = {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ page?: string | string[] }>;
};

export default async function DocumentPage({ params, searchParams }: Props) {
  const { id } = await params;
  const page = Number((await searchParams).page);
  return (
    <MembersOnly to="read the law library">
      <Reader id={id} startPage={Number.isInteger(page) && page > 0 ? page : 1} />
    </MembersOnly>
  );
}
