import type { Source } from "@/lib/api/client";

type Box = Source["line_boxes"][number];

/** Boxes on one page as shares of the page, so they fit at any zoom. */
export function marksOnPage(boxes: Box[], page: number, size: { width: number; height: number }) {
  return boxes
    .filter((box) => box.page === page)
    .map(({ bbox: [x0, y0, x1, y1] }) => ({
      left: `${(x0 / size.width) * 100}%`,
      top: `${(y0 / size.height) * 100}%`,
      width: `${((x1 - x0) / size.width) * 100}%`,
      height: `${((y1 - y0) / size.height) * 100}%`,
    }));
}

/** "Income Tax Ordinance, 2001 > Part IV > Section 9(1): Title" as its last, most exact step. */
export const place = (text: string) => text.split("\n")[0]!.split(" > ").at(-1)!;
