"""Find people, firms and street addresses in official letters, by rules.

Letters put names in predictable places: after a label ("Taxpayer:"), a title ("Mr."), a relation
("S/o"), under "To," or above an officer's title. A name found once is then masked everywhere in
the document, so "Dear Noreen" is covered by "Ms. Sadia Noreen" in the address block.

Names in running text ("purchased from Nasreen Akhtar") follow no such rule. A small local model
finds those; rules then drop the letter's own vocabulary from what it reports.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal, Protocol

from kaghaz.core.types import NamedSpan

Kind = Literal["NAME", "ADDRESS"]

_UPPER = "A-Z"
_WORD = rf"[{_UPPER}][\w'’.-]*"
_JOIN = r"(?:ul|ud|ur|uz|us|bin|bint|al|e|and|&)"
_PERSON = rf"{_WORD}(?:[ ]+(?:{_JOIN}[ ]+)?{_WORD}){{0,5}}"
_URDU = r"[\u0600-\u06ff]+"
_URDU_PERSON = rf"{_URDU}(?:[ ]+{_URDU}){{0,4}}"

_TITLE = r"(?:Mr|Mrs|Ms|Miss|Dr|Engr|Prof|Messrs|M/s)\b\.?(?:\s*/\s*(?:Mrs|Ms|Miss)\b\.?)*"
_NAME_LABEL = (
    r"(?:(?:full\s+)?name(?:\s+of\s+(?:the\s+)?[\w ]{3,30})?|(?:taxpayer|registered\s+person|"
    r"proprietor|partner|director|principal\s+officer|father|husband|company|business|firm)"
    r"(?:['’]?s)?(?:\s+name)?|attention|attn|to|from)"
)
_ADDRESS_LABEL = (
    r"(?:(?:business|registered|residential|postal|mailing|home|office|permanent|present)\s+)?"
    r"(?:address|registered\s+office)"
)
_OFFICER = re.compile(
    r"\b(?:commissioner|DCIR|ACIR|officer\s+inland\s+revenue|inland\s+revenue\s+officer|"
    r"inspector|auditor|director)\b|کمشنر|آفیسر",
    re.IGNORECASE,
)
_PREMISES = r"(?:House|H\.?|Flat|Plot|Shop|Office|Suite|Apartment|Apt\.?|Room|Chak|Village|Khasra)"
# "Office of the Commissioner" is not an address, so a number is required.
_STREET = re.compile(rf"(?<![\w/]){_PREMISES}\s*(?:No\.?|\#)?\s*\d[\w/-]*\b[^\n;]*")

_FIELD_END = re.compile(
    r"\s{2,}|\t|\[(?:CNIC|NTN|STRN|PHONE|EMAIL|IBAN|PASSPORT|ACCOUNT)_\d+\]|[(;|]"
    r"|,?\s+(?:holder|bearing|having|CNIC|NTN|STRN|resident|proprietor)\b"
)
_RELATION = r"(?:[SDW]\s*/\s*o|son(?:\s*/\s*daughter)?\s+of|daughter\s+of|wife\s+of|C\s*/\s*o)"

# Words that look like names on a letter but are not: masking them would destroy the notice.
_NOT_NAMES = frozenset(
    """
    income tax sales federal excise customs act ordinance rules rule section sections schedule
    commissioner deputy assistant additional chief inland revenue officer office regional large
    taxpayers taxpayer corporate board government pakistan notice show cause order subject date
    dated year return assessment amendment recovery audit penalty documents required information
    statement bank unit zone range circle islamabad lahore karachi peshawar quetta multan sialkot
    faisalabad rawalpindi hyderabad gujranwala madam sir dear registered person the this you your
    whereas please to all of for law legal wealth accounts respected and director
    general principal private limited pvt ltd company traders mills industries enterprises
    foods textile electronics logistics corporation brothers sons services
        name address father husband dcir acir irs iris fbr pral cnic ntn strn pakistani wealth
    sheet form invoice invoices
    january february march april may june july august september october november december
    """.split()  # noqa: SIM905  # reason: readable word list
)
_URDU_NOT_NAMES = frozenset(
    """
    فیڈرل بورڈ آف ریونیو ریجنل ٹیکس آفس دفعہ نوٹس تاریخ کمشنر ڈپٹی اسسٹنٹ ان لینڈ صاحب جناب نمبر
        کی کا کے کو سے میں اور پاکستان انکم سیلز آرڈیننس ایکٹ ویلتھ بینک اسٹیٹمنٹ یوٹیلیٹی بل
    جائیداد رجسٹری سال گوشوارہ
    لاہور کراچی اسلام آباد پشاور کوئٹہ ملتان سیالکوٹ فیصل راولپنڈی حیدرآباد گوجرانوالہ
    """.split()  # noqa: SIM905  # reason: readable word list
)
_MIN_PART = 3
_PLACEHOLDER = re.compile(r"\[[A-Z]+_\d+\]")
_MORE_WORDS = re.compile(rf"(?:[ ]+{_WORD})+")
_MIN_SCORE = 0.5
_MIN_SCORE_ONE_WORD = 0.8  # one wrong word would be masked all over the letter


@dataclass(frozen=True, slots=True)
class Found:
    """A name or address as printed."""

    kind: Kind
    value: str


def _i(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.MULTILINE)


# A form may print two fields on one line, two or more spaces apart, without colons.
_START = r"(?:^|[ ]{2})[ ]*"
_COLON = r"(?:[ ]*[:\-–][ ]*|[ ]{2,})"
_NAME_PATTERNS = (
    _i(rf"{_START}(?i:{_NAME_LABEL}){_COLON}(?i:{_TITLE}[ ]*)?(?P<value>[^\n]+)"),
    # Without a colon only unmistakable labels count: "To furnish" is not a name.
    _i(
        r"^[ ]*(?i:taxpayer(?:['’]?s)?\s+name|name\s+of\s+(?:the\s+)?(?:taxpayer|"
        rf"registered\s+person|company)|principal\s+officer|proprietor|father['’]?s?\s+name)"
        rf"[ ]+(?P<value>{_PERSON})"
    ),
    _i(rf"(?<![\w/])(?:{_TITLE})[ ]*(?P<value>{_PERSON})"),
    _i(rf"(?<![\w/])(?i:{_RELATION})[ ]+(?P<value>{_PERSON})"),
    _i(rf"(?P<value>{_PERSON})[ ]+(?i:{_RELATION})[ ]"),
    _i(rf"(?i:\bsd/?-?|\bsigned\s+by)[ :]*(?P<value>{_PERSON})"),
    _i(rf"\b(?i:proprietor|director|partner|owner)\s+of\s+(?P<value>{_PERSON})"),
    _i(rf"\b(?i:served\s+(?:up)?on|addressed\s+to|issued\s+to)\s+(?P<value>{_PERSON})"),
    _i(rf"(?:جناب|محترمہ?|مسماۃ|مسٹر)[ ]+(?P<value>{_URDU_PERSON}?)(?=[ ]+صاحب|[ ]+ولد|[،,\n]|$)"),
    _i(rf"^[ ]*(?:نام|ولدیت|والد کا نام)[ ]*:[ ]*(?P<value>{_URDU_PERSON}?)(?=[ ]+ولد|[،,\n]|$)"),
    _i(rf"\bولد[ ]+(?P<value>{_URDU_PERSON}?)(?=[،,\n]|$)"),
)
_ADDRESS_PATTERNS = (
    _i(rf"{_START}(?i:{_ADDRESS_LABEL})(?:{_COLON}|[ ])(?P<value>[^\n]{{6,}})"),
    _i(
        r"\b(?i:resident\s+of|residing\s+at|r/o|situated\s+at|located\s+at)[ ]+(?P<value>[^\n]{6,})"
    ),
    _i(r"^[ ]*(?:پتہ|پتا|رہائش)[ ]*:[ ]*(?P<value>[^\n]+)"),
)
_ALONE = re.compile(rf"^[ ]*\(?(?P<value>{_PERSON}|{_URDU_PERSON})\)?,?[ ]*$")
_ADDRESSEE = re.compile(r"^[ ]*To[ ]*[:,]?[ ]*$", re.IGNORECASE)
_BLOCK_END = re.compile(
    r"^\s*$|^\s*(?:\[|subject|re\b|dear|respected|date|no\.|ntn|cnic|strn|document|tax\s+year)",
    re.IGNORECASE,
)
_SENTENCE_WORDS = 1
_MAX_BLOCK = 6  # lines of name and address under "To,"


def find_names_and_addresses(text: str) -> list[Found]:
    """People, firms and addresses in a letter, longest first.

    Args:
        text: The letter, one printed line per line, with identifiers already replaced.

    Returns:
        Distinct values, longest first, so that masking a full name comes before its parts.
    """
    found = [*_labelled(text), *_address_block(text), *_signatures(text)]
    distinct = {(f.kind, f.value.casefold()): f for f in found}
    return sorted(distinct.values(), key=lambda f: (f.kind == "NAME", -len(f.value)))


class NameModel(Protocol):
    """Finds people, firms and places in text."""

    def find(self, text: str) -> list[NamedSpan]:
        """Spans with positions in ``text``; blocking and CPU-heavy."""
        ...


def names_in_running_text(text: str, model: NameModel) -> list[Found]:
    """What the model finds after the rules have run, without the letter's own vocabulary.

    Args:
        text: The letter with rule-found names already replaced by placeholders.
        model: The local name-finding model.

    Returns:
        Distinct values, longest first. Places count as addresses.
    """
    found: dict[tuple[Kind, str], Found] = {}
    for span in model.find(text):
        value = _whole_name(text, span)
        if value and span.score >= (_MIN_SCORE if " " in value else _MIN_SCORE_ONE_WORD):
            kind: Kind = "ADDRESS" if span.label == "LOC" else "NAME"
            found[(kind, value.casefold())] = Found(kind, value)
    return sorted(found.values(), key=lambda f: -len(f.value))


def _whole_name(text: str, span: NamedSpan) -> str | None:
    """The span with the capitalised words that follow it, or ``None`` if it is no name.

    Models often stop early: "Crescent" for "Crescent Moon Fabrics".
    """
    if any(p.start() < span.end and span.start < p.end() for p in _PLACEHOLDER.finditer(text)):
        return None
    rest = _MORE_WORDS.match(text, span.end)
    value = " ".join(text[span.start : rest.end() if rest else span.end].split()).strip(" .,:-–")
    words = {w.casefold() for w in re.findall(r"\w+", value)}
    if not words or words <= (_NOT_NAMES | _URDU_NOT_NAMES):
        return None
    return value if re.search(r"[^\W\d_]{3}", value) else None


def name_parts(name: str) -> list[str]:
    """Words of a name that identify a person on their own ("Dear Noreen")."""
    words = re.findall(r"[\w'’-]+", name)
    return [
        w
        for w in words
        if len(w) >= _MIN_PART
        and w.casefold() not in _NOT_NAMES
        and w not in _URDU_NOT_NAMES
        and not re.fullmatch(_JOIN, w, re.IGNORECASE)
    ]


def _labelled(text: str) -> Iterator[Found]:
    for pattern in _NAME_PATTERNS:
        for match in pattern.finditer(text):
            if name := _clean_name(match["value"]):
                yield Found("NAME", name)
    for pattern in (*_ADDRESS_PATTERNS, _STREET):
        for match in pattern.finditer(text):
            value = match["value"] if "value" in pattern.groupindex else match[0]
            if address := _clean_address(value):
                yield Found("ADDRESS", address)


def _address_block(text: str) -> Iterator[Found]:
    """The lines under "To," (or "To: name"): a name, then a firm or an address."""
    lines = text.split("\n")
    for n, line in enumerate(lines):
        alone = _ADDRESSEE.match(line)
        if not alone and not re.match(r"^[ ]*To[ ]*:", line):
            continue
        block: list[str] = []
        for following in lines[n + 1 : n + 1 + _MAX_BLOCK]:
            if _BLOCK_END.match(following):
                break
            block.append(following)
        for position, printed in enumerate(block):
            if position == 0 and alone:
                if name := _clean_name(re.sub(rf"^\s*{_TITLE}\s*", "", printed)):
                    yield Found("NAME", name)
            elif _is_address_line(printed) and (address := _clean_address(printed)):
                yield Found("ADDRESS", address)


def _is_address_line(line: str) -> bool:
    """Addresses are printed in capitals; a line with several plain words is a sentence."""
    plain = re.findall(r"\b[a-z]{4,}\b", line)
    return len(plain) < _SENTENCE_WORDS and not re.match(rf"\s*{_TITLE}", line)


def _signatures(text: str) -> Iterator[Found]:
    """A name alone on the line above an officer's title, or before it on the same line."""
    lines = text.split("\n")
    for line, below in pairwise(lines):
        match = _ALONE.match(line)
        if match and _OFFICER.search(below) and (name := _clean_name(match["value"])):
            yield Found("NAME", name)


def _clean_name(value: str) -> str | None:
    """The name itself, or ``None`` if the words are the letter's own vocabulary."""
    value = _FIELD_END.split(value.strip())[0]
    value = re.split(rf"\s+(?i:{_RELATION})\s", value)[0].split(",")[0].strip(" .:-–")
    generic = {w.casefold() for w in re.findall(r"\w+", value)} <= _NOT_NAMES
    return None if generic or not re.search(r"[^\W\d_]{2}", value) else value


def _clean_address(value: str) -> str | None:
    value = _FIELD_END.split(value.strip())[0].strip(" .,:-–")
    words = re.findall(r"\w+", value)
    return value if words and any(w.casefold() not in _NOT_NAMES for w in words) else None
