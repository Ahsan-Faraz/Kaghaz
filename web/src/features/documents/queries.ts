import { queryOptions } from "@tanstack/react-query";

import { api, API_URL, RequestFailed, signedFetch } from "@/lib/api/client";

export const lawQuery = queryOptions({
  queryKey: ["documents", "law"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/documents", {
      params: { query: { scope: "public", limit: 100 } },
    });
    if (!data) throw new RequestFailed(response.status);
    return data.items;
  },
});

export const documentQuery = (id: string) =>
  queryOptions({
    queryKey: ["documents", id],
    queryFn: async () => {
      const { data, response } = await api.GET("/api/v1/documents/{document_id}", {
        params: { path: { document_id: id } },
      });
      if (!data) throw new RequestFailed(response.status);
      return data;
    },
  });

/** The PDF itself. Law PDFs don't change, so one download serves the whole visit. */
export const fileQuery = (id: string) =>
  queryOptions({
    queryKey: ["documents", id, "file"],
    queryFn: async () => {
      const response = await signedFetch(new Request(`${API_URL}/api/v1/documents/${id}/file`));
      if (!response.ok) throw new RequestFailed(response.status);
      return response.blob();
    },
    staleTime: Infinity,
  });
