import createClient from "openapi-fetch";

// `schema.d.ts` is generated from the API's OpenAPI spec: `pnpm api:types`. Never hand-write API types.
// import type { paths } from "./schema";

export const api = createClient({
  baseUrl: process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000",
  credentials: "include", // refresh token lives in an HttpOnly cookie
});
