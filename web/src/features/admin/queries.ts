import { queryOptions } from "@tanstack/react-query";

import { api, RequestFailed } from "@/lib/api/client";

const MESSAGES = {
  403: "Only the account's admin can review held files.",
  404: "This file doesn't exist, or it isn't yours.",
  409: "Someone has already decided about this file. Reload the page.",
};

export const heldQuery = queryOptions({
  queryKey: ["admin", "held"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/admin/held-documents", {
      params: { query: { limit: 100 } },
    });
    if (!data) throw new RequestFailed(response.status, MESSAGES);
    return data.items;
  },
});

export type Choice = "release" | "reject";

export async function decide(id: string, choice: Choice) {
  const at = { params: { path: { document_id: id } } };
  const { data, response } =
    choice === "release"
      ? await api.POST("/api/v1/admin/held-documents/{document_id}/release", at)
      : await api.POST("/api/v1/admin/held-documents/{document_id}/reject", at);
  if (!data) throw new RequestFailed(response.status, MESSAGES);
}
