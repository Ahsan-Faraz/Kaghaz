import { queryOptions } from "@tanstack/react-query";

import { api, RequestFailed } from "@/lib/api/client";

/** The signed-in person and their role. */
export const meQuery = queryOptions({
  queryKey: ["me"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/users/me");
    if (!data) throw new RequestFailed(response.status);
    return data;
  },
});
