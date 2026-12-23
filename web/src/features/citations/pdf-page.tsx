"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Document, Page, pdfjs } from "react-pdf";

import { fileQuery } from "@/features/documents/queries";
import type { Source } from "@/lib/api/client";

import { marksOnPage } from "./highlight";

pdfjs.GlobalWorkerOptions.workerSrc = "/pdfjs/pdf.worker.min.mjs";
const OPTIONS = { wasmUrl: "/pdfjs/wasm/" };

type Props = {
  documentId: string;
  page: number;
  boxes?: Source["line_boxes"];
  onLoad?: (pages: number) => void;
};

/** One page of a stored PDF at the width of its container, with the cited lines marked. */
export default function PdfPage({ documentId, page, boxes = [], onLoad }: Props) {
  const file = useQuery(fileQuery(documentId));
  const frame = useRef<HTMLDivElement>(null);
  const firstMark = useRef<HTMLSpanElement>(null);
  const [width, setWidth] = useState(0);
  const [size, setSize] = useState<{ page: number; width: number; height: number } | null>(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) =>
      setWidth(Math.floor(entry!.contentRect.width)),
    );
    observer.observe(frame.current!);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    firstMark.current?.scrollIntoView({ block: "center" });
  }, [size]);

  const loading = (
    <p role="status" className="p-6">
      Fetching the page…
    </p>
  );
  return (
    <div ref={frame} className="sheet relative min-h-96 w-full">
      {file.error && (
        <p role="alert" className="text-ribbon p-6 font-bold">
          {file.error.message}
        </p>
      )}
      {file.isPending && loading}
      {file.data && width > 0 && (
        <Document
          file={file.data}
          options={OPTIONS}
          loading={loading}
          error={
            <p role="alert" className="text-ribbon p-6 font-bold">
              This PDF couldn&apos;t be opened.
            </p>
          }
          onLoadSuccess={(pdf) => onLoad?.(pdf.numPages)}
        >
          <Page
            pageNumber={page}
            width={width}
            loading={loading}
            renderTextLayer={false}
            renderAnnotationLayer={false}
            onLoadSuccess={(p) =>
              setSize({ page, width: p.originalWidth, height: p.originalHeight })
            }
          >
            {size?.page === page &&
              marksOnPage(boxes, page, size).map((style, i) => (
                <span
                  key={i}
                  ref={i === 0 ? firstMark : null}
                  style={style}
                  className="bg-marker absolute mix-blend-multiply"
                />
              ))}
          </Page>
        </Document>
      )}
    </div>
  );
}
