import { infiniteQueryOptions, queryOptions } from "@tanstack/react-query";

import { api, RequestFailed, type NewApiKey, type Role } from "@/lib/api/client";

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

const PEOPLE = {
  403: "Only an active admin can manage people.",
  404: "This person isn't in your firm.",
  409: "This email address can't be added. It may already have an account.",
  422: "Check the email address. It isn't in a form we can accept.",
};

export const peopleQuery = queryOptions({
  queryKey: ["admin", "people"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/users", {
      params: { query: { limit: 100 } },
    });
    if (!data) throw new RequestFailed(response.status, PEOPLE);
    return data;
  },
});

/** Adds someone with a password made here. Returns it: this is the only time it can be shown. */
export async function addPerson({ email, role }: { email: string; role: Role }) {
  const password = makePassword();
  const { data, response } = await api.POST("/api/v1/users", { body: { email, password, role } });
  if (!data) throw new RequestFailed(response.status, PEOPLE);
  return { email: data.email, password };
}

export async function changePerson(id: string, change: { role?: Role; is_active?: boolean }) {
  const { data, response } = await api.PATCH("/api/v1/users/{user_id}", {
    params: { path: { user_id: id } },
    body: change,
  });
  if (!data)
    throw new RequestFailed(response.status, {
      ...PEOPLE,
      409: "You can't change your own account. Ask another admin.",
    });
}

const LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"; // without letters that look alike

/** 16 random characters in groups of four: about 79 bits, and easy to read out. */
export function makePassword(): string {
  let password = "";
  while (password.length < 16)
    for (const byte of crypto.getRandomValues(new Uint8Array(16)))
      // The highest bytes are skipped, or the first letters would come up more often.
      if (byte < 256 - (256 % LETTERS.length) && password.length < 16)
        password += LETTERS[byte % LETTERS.length];
  return password.match(/.{4}/g)!.join("-");
}

const KEYS = {
  403: "Only an active admin can manage keys.",
  404: "This key doesn't exist, or it isn't yours.",
  422: "Give the key a name of 1 to 100 characters.",
};

export const keysQuery = queryOptions({
  queryKey: ["admin", "keys"],
  queryFn: async () => {
    const { data, response } = await api.GET("/api/v1/api-keys", {
      params: { query: { limit: 100 } },
    });
    if (!data) throw new RequestFailed(response.status, KEYS);
    return data;
  },
});

export async function makeKey(wanted: NewApiKey) {
  const { data, response } = await api.POST("/api/v1/api-keys", { body: wanted });
  if (!data) throw new RequestFailed(response.status, KEYS);
  return data;
}

export async function cancelKey(id: string) {
  const { response } = await api.DELETE("/api/v1/api-keys/{key_id}", {
    params: { path: { key_id: id } },
  });
  if (!response.ok) throw new RequestFailed(response.status, KEYS);
}

export const activityQuery = infiniteQueryOptions({
  queryKey: ["admin", "activity"],
  queryFn: async ({ pageParam }) => {
    const { data, response } = await api.GET("/api/v1/audit", {
      params: { query: { limit: 50, cursor: pageParam } },
    });
    if (!data)
      throw new RequestFailed(response.status, { 403: "Only an admin can see the activity log." });
    return data;
  },
  initialPageParam: null as string | null,
  getNextPageParam: (page) => page.next_cursor,
  staleTime: 0,
});
