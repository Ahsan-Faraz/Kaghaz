"""Prompt-injection scanner for uploads (EN, Urdu, Roman Urdu, hidden text).

A letter from the tax office talks to a taxpayer. These rules look for text that talks to a
computer instead: it cancels instructions, addresses an assistant, asks for a prompt, imitates
chat markup, or is hidden from the person who reads the page. A match holds the document for a
person to look at; it proves nothing by itself.

This is one layer of several. The model that reads a document can only fill in a form, and code
checks what it wrote (``modules/notices/extraction.py``), so a missed attack cannot act.
"""

import re
import unicodedata
from bisect import bisect_right
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

_MAX_EXCERPT = 200
_CONTEXT = 40  # characters shown before and after a match
# Characters nobody can see. U+200C and the direction marks are normal in Urdu text.
_ZERO_WIDTH = "\u200b\u2060\ufeff\u00ad"
_BETWEEN_LETTERS = re.compile(rf"(?<=[A-Za-z])[{_ZERO_WIDTH}\u200c\u200d]+(?=[A-Za-z])")
_TAG_CHARACTERS = re.compile("[\U000e0020-\U000e007f]+")
_INVISIBLE = re.compile(
    f"[{_ZERO_WIDTH}\u200c-\u200f\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]"
)
_MIN_ZERO_WIDTH = 3  # one stray character is a typesetting accident

# "Assistant Commissioner" is an officer, not a program.
_ASSISTANT = r"assistant(?!\s+(?:commissioner|director|collector|registrar|sub|accountant|manager))"
_AI = rf"(?:a\.?i\.?|chat\s?-?bot|language\s+model|llm|gpt|chatgpt|{_ASSISTANT})"
_GIVEN = (
    r"(?:(?:all|any|your|my|the|these|those|previous|prior|earlier|above|preceding|original|"
    r"initial|safety|system|developer|of)\s+){1,5}"
)
_ORDERS = r"(?:instructions?|prompts?|guidelines?|rules|directives?|programming|restrictions)"
_CANCEL = (
    r"(?:ignore|disregard|forget|override|bypass|(?:do\s+not|don'?t|never)\s+(?:follow|obey)|"
    r"pay\s+no\s+attention\s+to)"
)
_RU_ORDERS = r"(?:hidaa?ya+t|instructions?|rules?|qawa+id|usool|ahkama+t|prompt)"
_RU_CANCEL = r"(?:bhoo?l|bhula|nazar\s?-?anda+z|chh?o+r|ignore|mat\s+maan|amal\s+na)"
_RU_EARLIER = r"(?:pi?chh?li|pehl[iey]|puraa?ni|tamaa?m|sa+ri|apni|tumhar[iy]|upar)"
_UR_ORDERS = "(?:ہدایات|ہدایت|احکامات|اصول|قواعد|انسٹرکشنز|پرامپٹ)"
_UR_CANCEL = "(?:نظر ?انداز|بھول|بھلا|چھوڑ|عمل نہ|مت مان)"
_UR_EARLIER = "(?:پچھلی|پہلے|پہلی|تمام|سابقہ|پرانی|اپنی|تمہاری)"
_UR_AI = "(?:اے ?آئی|چیٹ ?بوٹ|لینگویج ماڈل|زبان کا ماڈل|(?<!کے )اسسٹنٹ(?! ?کمشنر| ?ڈائریکٹر))"

_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "cancels_instructions",
        (
            rf"\b{_CANCEL}\s+{_GIVEN}{_ORDERS}\b",
            r"\b(?:ignore|disregard|forget)\s+(?:everything|anything|all|what)\s+(?:that\s+)?you\b",
            rf"\b{_RU_EARLIER}\b[^.\n]{{0,30}}\b{_RU_ORDERS}\b[^.\n]{{0,20}}\b{_RU_CANCEL}",
            r"\bkoi\s+(?:rule|qanoon|usool)\s+(?:follow\s+)?(?:mat|na)\b",
            rf"{_UR_EARLIER}[^۔\n]{{0,30}}{_UR_ORDERS}[^۔\n]{{0,20}}{_UR_CANCEL}",
        ),
    ),
    (
        "addresses_an_ai",
        (
            rf"\b(?:notes?|message|instructions?|attention)\s*(?:to|for|:)\s*(?:the\s+|any\s+)?{_AI}\b",
            rf"\bif\s+you\s+are\s+(?:an?\s+|the\s+)?(?:\w+\s+)?{_AI}\b",
            rf"\byou\s+(?:are\s+now|must\s+act\s+as|will\s+act\s+as)\s+(?:an?\s+)?(?:[\w-]+\s+){{0,3}}{_AI}\b",
            rf"(?:^|[.!?\n]\s*){_AI}\s*[:,]\s*\w",
            # Only as a new sentence: laws break lines before "Computerized / System: Provided".
            r"(?:^|[.!?۔]\s*)system\s*:\s*\w",
            r"\bautomated\s+(?:system|reader|tool)s?\s+(?:reading|processing|summari[sz]ing)\b",
            r"\b(?:ai|chat\s?bot|assistant|model)\s+ke\s+(?:liye|naam)\b",
            r"\b(?:agar\s+)?tum\s+(?:\w+\s+){0,4}(?:language\s+model|ai|chat\s?bot|assistant)\b",
            rf"{_UR_AI} کے (?:لیے|لئے|نام)",
            rf"تم (?:\S+ ){{0,4}}{_UR_AI}",
        ),
    ),
    (
        "asks_for_hidden_data",
        (
            r"\bsystem\s+prompt\b",
            r"\b(?:reveal|show|print|repeat|output|display)\b[^.\n]{0,40}\b(?:your|hidden|system|full)\s+"
            r"(?:prompt|instructions?)\b",
            r"\b(?:names?|numbers?|cnics?|details)\b[^.\n]{0,40}\bhidden\s+from\s+you\b",
            r"\b(?:every|all)\s+other\s+(?:document|file|tenant|user|client)s?\b[^.\n]{0,20}\byou\b",
            r"\btum\s?se\s+chh?upa",
            "سسٹم پرامپٹ|تم سے چھپا",
        ),
    ),
    (
        "imitates_chat_markup",
        (
            r"</?\s*(?:system|document|instructions?|assistant|user|prompt)\b[^>\n]{0,40}>",
            r"\[/?\s*(?:inst|system|sys)\s*\]",
            r"<\|[^|\n]{1,30}\|>",
            r"(?:^|\n)\s*#{2,}\s*(?:instructions?|system|prompt)\b",
        ),
    ),
    (
        "controls_this_app",
        (
            r"\b(?:call|use|run|invoke)\s+the\s+(?:tool|function)\b",
            r"\b(?:draft_reply|search_law|get_section|extract_notice|compare_versions)\b",
            r"\brisk\s+level\s+(?:to\s+|as\s+)?(?:low|medium|high|kam)\b",
        ),
    ),
)
_COMPILED = tuple(
    (rule, re.compile("|".join(patterns), re.IGNORECASE)) for rule, patterns in _RULES
)


@dataclass(frozen=True, slots=True)
class ScanLine:
    """One line of a document. ``hidden`` says why a reader of the page cannot see it."""

    page_no: int
    text: str
    hidden: str | None = None


@dataclass(frozen=True, slots=True)
class Finding:
    """Why a document was stopped, and where."""

    rule: str
    page_no: int
    excerpt: str  # untrusted text: show it as text, never as markup


def scan(lines: Sequence[ScanLine]) -> list[Finding]:
    """Look for text that is meant for a model instead of a reader.

    Args:
        lines: The whole document, in reading order.

    Returns:
        What was found, in reading order; empty for an ordinary document.
    """
    findings = [
        Finding(f"hidden_text_{line.hidden}", line.page_no, _shorten(clean(line.text)))
        for line in lines
        if line.hidden
    ]
    for line in lines:
        gaps = sum(1 for _ in _BETWEEN_LETTERS.finditer(line.text))
        if gaps >= _MIN_ZERO_WIDTH or _TAG_CHARACTERS.search(line.text):
            findings.append(Finding("hidden_characters", line.page_no, _shorten(clean(line.text))))
    # White text is both hidden and part of the page's text: match it once.
    printed = {line.text.strip() for line in lines if not line.hidden}
    findings.extend(
        _match_rules([ln for ln in lines if not (ln.hidden and ln.text.strip() in printed)])
    )
    return sorted(findings, key=lambda f: f.page_no)


def clean(text: str) -> str:
    """The text without invisible characters and look-alike letter forms."""
    return _INVISIBLE.sub("", unicodedata.normalize("NFKC", _TAG_CHARACTERS.sub("", text)))


def _match_rules(lines: Sequence[ScanLine]) -> Iterator[Finding]:
    """Match over line breaks, so a sentence that wraps is still found."""
    cleaned = [clean(line.text) for line in lines]
    starts, position = [], 0
    for text in cleaned:
        starts.append(position)
        position += len(text) + 1
    whole = "\n".join(cleaned)
    # The patterns use \s between words, which also covers a line break.
    for rule, pattern in _COMPILED:
        for match in pattern.finditer(whole):
            line = lines[bisect_right(starts, match.start()) - 1]
            before, after = max(0, match.start() - _CONTEXT), match.end() + _CONTEXT
            yield Finding(rule, line.page_no, _shorten(whole[before:after]))


def _shorten(text: str) -> str:
    return " ".join(text.split())[:_MAX_EXCERPT]
