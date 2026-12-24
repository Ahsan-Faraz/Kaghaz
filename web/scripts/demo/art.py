"""Real pages of the law for the film's paper cut-outs: python web/scripts/demo/art.py <out folder>."""

import json
import sys
from pathlib import Path

import pymupdf

OUT = Path(sys.argv[1])
ORDINANCE = Path("data/raw/ito-2001-amended-2026-06-30.pdf")
SALES_TAX = Path("data/raw/sta-1990-updated-2026-06-30.pdf")


def save(document: pymupdf.Document, number: int, name: str, width: int) -> float:
    """Save one page as a picture and return its scale."""
    page = document[number - 1]
    scale = width / page.rect.width
    page.get_pixmap(matrix=pymupdf.Matrix(scale, scale)).save(OUT / f"{name}.png")
    return scale


def lines(document: pymupdf.Document, number: int, first: str, last: str) -> list[list[float]]:
    """Boxes of the lines from the one containing ``first`` to the one containing ``last``."""
    rows: dict[int, list[tuple[float, ...]]] = {}
    for word in document[number - 1].get_text("words"):
        rows.setdefault(round((word[1] + word[3]) / 2 / 7), []).append(word)
    found, inside = [], False
    for _, words in sorted(rows.items()):
        text = " ".join(w[4] for w in sorted(words))
        inside = inside or first in text
        if inside:
            found.append(
                [min(w[0] for w in words), min(w[1] for w in words)]
                + [max(w[2] for w in words), max(w[3] for w in words)]
            )
        if inside and last in text:
            break
    return found


ordinance, sales_tax = pymupdf.open(ORDINANCE), pymupdf.open(SALES_TAX)
for i, page in enumerate((1, 160, 420, 564, 581, 700)):
    save(ordinance, page, f"pile{i}", 620)
art = {
    "record": {
        "scale": save(sales_tax, 62, "record", 2400),
        "lines": lines(sales_tax, 62, "Retention of record", "finalized"),
    },
    "sport": {
        "scale": save(ordinance, 564, "sport", 2400),
        "lines": [list(r) for r in ordinance[563].search_for("15% of the gross amount payable")],
        "end": [list(r) for r in ordinance[563].search_for("in case of sportspersons")],
    },
}
(OUT / "art.json").write_text(json.dumps(art))
print(json.dumps(art))
