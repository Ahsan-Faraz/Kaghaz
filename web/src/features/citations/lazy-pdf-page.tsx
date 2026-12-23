"use client";

import dynamic from "next/dynamic";

/** The PDF reader only works in a browser, and is large: load it when a page is opened. */
export const PdfPage = dynamic(() => import("./pdf-page"), {
  ssr: false,
  loading: () => (
    <p role="status" className="sheet min-h-96 p-6">
      Opening the PDF reader…
    </p>
  ),
});
