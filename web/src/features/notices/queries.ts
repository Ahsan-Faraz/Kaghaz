import { queryOptions } from "@tanstack/react-query";

import {
  api,
  API_URL,
  RequestFailed,
  signedFetch,
  type Language,
  type LawDocument,
  type Notice,
  type NoticeSummary,
} from "@/lib/api/client";

const MESSAGES = {
  403: "Your account can read notices, but not add them or draft replies.",
  404: "This notice doesn't exist, or it isn't yours.",
  409: "This notice is being read right now. Try again in a minute.",
  422: "This notice doesn't exist, or it isn't yours.",
  429: "That's a lot of notices at once. Wait a while, then try again.",
};
const SLOW = 60_000; // reading starts within seconds when the reader is running

/** An uploaded file and, once its pages have been read, the notice in it. */
export type Upload = { file: LawDocument; notice: NoticeSummary | null; slow: boolean };

/** Held, failed and finished uploads don't change by themselves. */
export function isWaiting({ file, notice }: Upload): boolean {
  if (file.status === "queued" || file.status === "processing") return true;
  if (file.status !== "ready") return false;
  return notice === null || notice.status === "queued" || notice.status === "processing";
}

export const uploadsQuery = queryOptions({
  queryKey: ["notices", "uploads"],
  queryFn: async (): Promise<Upload[]> => {
    const [files, notices] = await Promise.all([
      api.GET("/api/v1/documents", {
        params: { query: { scope: "tenant", kind: "notice", limit: 100 } },
      }),
      api.GET("/api/v1/notices", { params: { query: { limit: 100 } } }),
    ]);
    if (!files.data) throw new RequestFailed(files.response.status, MESSAGES);
    if (!notices.data) throw new RequestFailed(notices.response.status, MESSAGES);
    const byFile = new Map(notices.data.items.map((n) => [n.document_id, n]));
    return files.data.items.map((file) => ({
      file,
      notice: byFile.get(file.id) ?? null,
      slow: file.status === "queued" && Date.now() - Date.parse(file.created_at) > SLOW,
    }));
  },
  refetchInterval: (query) => (query.state.data?.some(isWaiting) ? 4000 : false),
});

export const noticeQuery = (id: string) =>
  queryOptions({
    queryKey: ["notices", id],
    queryFn: async (): Promise<Notice> => {
      const { data, response } = await api.GET("/api/v1/notices/{notice_id}", {
        params: { path: { notice_id: id } },
      });
      if (!data) throw new RequestFailed(response.status, MESSAGES);
      return data as Notice; // openapi-fetch widens the four box coordinates to number[]
    },
    refetchInterval: ({ state: { data } }) =>
      data?.status === "queued" || data?.status === "processing" ? 4000 : false,
  });

/** Uploads a notice. `false`: the same file was already here. */
export async function addNotice(file: File, title: string): Promise<boolean> {
  const body = new FormData();
  body.set("file", file);
  if (title.trim()) body.set("title", title.trim());
  const response = await signedFetch(
    new Request(`${API_URL}/api/v1/documents`, { method: "POST", body }),
  );
  if (!response.ok)
    throw new RequestFailed(response.status, {
      ...MESSAGES,
      409: "This file is already in Kaghaz as a court judgment.",
      413: "This file is too large. The limit is 25 MB.",
      422: "This file can't be read. Use a PDF without a password, with up to 300 pages.",
    });
  return response.status === 202;
}

export async function readAgain(documentId: string, language: Language) {
  const { data, response } = await api.POST("/api/v1/notices", {
    body: { document_id: documentId, language },
  });
  if (!data) throw new RequestFailed(response.status, MESSAGES);
}

export async function draftReply(id: string): Promise<string> {
  const { data, response } = await api.POST("/api/v1/notices/{notice_id}/draft-reply", {
    params: { path: { notice_id: id } },
  });
  if (!data) throw new RequestFailed(response.status, MESSAGES);
  return data.text;
}
