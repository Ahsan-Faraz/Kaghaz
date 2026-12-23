import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      "react/no-danger": "error", // never render model/document text as HTML
      "no-restricted-globals": [
        "error",
        { name: "localStorage", message: "Never store tokens in localStorage." },
      ],
    },
  },
  globalIgnores([
    ".next/**",
    "out/**",
    "build/**",
    "public/pdfjs/**",
    "next-env.d.ts",
    "src/lib/api/schema.d.ts",
  ]),
]);
