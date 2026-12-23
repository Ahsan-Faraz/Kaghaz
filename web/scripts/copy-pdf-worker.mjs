// The PDF reader runs in a worker served from our own site (no outside server).
import { cpSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const fromReactPdf = createRequire(createRequire(import.meta.url).resolve("react-pdf"));
const pdfjs = dirname(fromReactPdf.resolve("pdfjs-dist/package.json"));
const target = fileURLToPath(new URL("../public/pdfjs/", import.meta.url));
mkdirSync(target, { recursive: true });
cpSync(join(pdfjs, "build/pdf.worker.min.mjs"), join(target, "pdf.worker.min.mjs"));
cpSync(join(pdfjs, "wasm"), join(target, "wasm"), { recursive: true });
