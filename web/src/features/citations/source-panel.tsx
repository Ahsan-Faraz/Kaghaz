import type { Source } from "@/lib/api/client";

import { place } from "./highlight";
import { PagePanel } from "./page-panel";

/** The printed page behind a citation. Give it a `key` per source. */
export function SourcePanel({ source, onClose }: { source: Source; onClose: () => void }) {
  return (
    <PagePanel
      label={`Source ${source.number}`}
      heading={place(source.text)}
      title={source.document_title}
      documentId={source.document_id}
      pageStart={source.page_start}
      pageEnd={source.page_end}
      boxes={source.line_boxes}
      onClose={onClose}
    />
  );
}
