"""Read who decided a case, when, and what it is about, from the words on its pages (no model).

Rules only, so a fact is either printed there or left empty. For published judgments a person has
checked court, number, date and topics (``data/judgments.toml``); for a firm's own case files these
rules are the only source, and the page says so.
"""

import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date

from kaghaz.core.enums import CaseTopic, Court, LawCode

_HEAD_LINES = 60  # court, number and hearing date are printed at the top
_TAIL_LINES = 25  # date of the decision is often only at the end


@dataclass(frozen=True, slots=True)
class SectionCount:
    """A section the case mentions, and how often."""

    law: LawCode | None  # None: the text does not say which law
    number: str  # "122", "7E", "214C": without subsection
    count: int


@dataclass(frozen=True, slots=True)
class CaseFacts:
    """Facts read from a judgment; a fact that is not printed is None or empty."""

    court: Court | None
    case_no: str | None
    decided_on: date | None
    sections: tuple[SectionCount, ...]
    topics: tuple[CaseTopic, ...]


def read_case_facts(lines: Sequence[str], *, today: date) -> CaseFacts:
    """Read all facts.

    Args:
        lines: The printed lines of the judgment, in reading order.
        today: A later date is a misread digit.
    """
    head = lines[:_HEAD_LINES]
    decided_on = find_date(lines)
    text = " ".join(lines)
    sections = count_sections(text)
    return CaseFacts(
        court=find_court(head),
        case_no=find_case_no(head),
        decided_on=decided_on if decided_on and decided_on <= today else None,
        sections=sections,
        topics=find_topics(text, sections),
    )


# ------------------------------------------------------------------------------------------ court

# Scans garble letters ("OF PAi WAN"), so only the part that tells the courts apart is needed.
_COURTS: tuple[tuple[Court, str], ...] = (
    (Court.FEDERAL_CONSTITUTIONAL_COURT, r"FEDERAL CONSTITUTIONAL COURT"),
    (Court.SUPREME_COURT, r"SUPREME COURT|(?<!HIGH )(?<!CONSTITUTIONAL )COURT OF ?PA"),
    (Court.ISLAMABAD_HIGH_COURT, r"ISLAMABAD ?HIGH COURT"),
    (Court.LAHORE_HIGH_COURT, r"LAHORE H[I1l]GH COURT"),
    (Court.SINDH_HIGH_COURT, r"SINDH HIGH COURT|HIGH COURT OF SINDH?"),
    (Court.PESHAWAR_HIGH_COURT, r"PESHAWAR HIGH COURT"),
    (Court.BALOCHISTAN_HIGH_COURT, r"BALOCHISTAN HIGH COURT|HIGH COURT OF [BH]ALOCH"),
    (Court.APPELLATE_TRIBUNAL, r"APPELL?ATE TRIBUNAL"),
)


def find_court(head: Sequence[str]) -> Court | None:
    """The court named first in the heading; capitals win, as a lower court is named in text."""
    text = " ".join(" ".join(head).split())
    for flags in (re.NOFLAG, re.IGNORECASE):
        found = [
            (match.start(), court)
            for court, pattern in _COURTS
            if (match := re.search(pattern, text, flags))
        ]
        if found:
            return min(found)[1]
    return None


# ------------------------------------------------------------------------------------ case number

_CASE_KINDS: tuple[tuple[str, str], ...] = (
    ("F.C.P.L.A.", r"F\.?\s?C\.?\s?P\.?\s?L\.?\s?A\.?"),
    ("C.P.L.A.", r"C\.?\s?P\.?\s?L\.?\s?A\.?|Civil Petitions? for Leave to Appeal"),
    ("C.A.", r"Civil Appeals?"),
    ("C.P.", r"Civil Petitions?|Constitution(?:al)? Petitions?|C\.\s?P\.?"),
    ("W.P.", r"Writ Petitions?|W\.?\s?P\.?"),
    ("I.C.A.", r"Intra[- ]Court Appeals?|I\.?\s?C\.?\s?A\.?"),
    ("I.T.R.A.", r"I\.?\s?T\.?\s?R\.?\s?A\.?|Income Tax Reference Application"),
    ("I.T.R.", r"I\.?\s?T\.?\s?R\.?|Income Tax References?"),
    ("S.T.R.", r"S\.?\s?T\.?\s?R\.?|Sales Tax References?"),
    ("P.T.R.", r"P\.?\s?T\.?\s?R\.?"),
    ("I.T.A.", r"I\.?\s?T\.?\s?A\.?"),
    ("S.T.A.", r"S\.?\s?T\.?\s?A\.?"),
    ("Suit", r"Suits?"),
)
_NUMBER = (
    r"\s*(?:N[o0]s?|Number)?\s?[.,:]*\s?(?P<number>(?:D-?\s?)?\d{1,6}(?:-[A-Z]{1,2})?)"
    r"(?P<bench>/[A-Z]{2,3})?(?P<more>[^A-Za-z]{0,160}?(?:to[^A-Za-z]{1,40})?)"
    r"(?:\s*(?:/|of)\s*|-)(?P<year>(?:19|20)\d{2})\b"
)
_CASES = tuple(
    (name, re.compile(rf"(?<![\w.])(?:{kind}){_NUMBER}", re.IGNORECASE))
    for name, kind in _CASE_KINDS
)
_LOWER_CASE = re.compile(r"(?:against|on appeal|passed|dated)\b[^()]*$", re.IGNORECASE)


def find_case_no(head: Sequence[str]) -> str | None:
    """The first case number in the heading, for example ``W.P. 1768/2021``."""
    text = " ".join(" ".join(head).split())
    found: list[tuple[int, int, str]] = []
    for order, (name, pattern) in enumerate(_CASES):
        for match in pattern.finditer(text):
            if _LOWER_CASE.search(text[max(0, match.start() - 120) : match.start()]):
                continue  # the number of the case that is appealed from
            number = match["number"].replace(" ", "").upper()
            label = f"{name} {number}{match['bench'] or ''}/{match['year']}"
            found.append((match.start(), order, label))
            break
    return min(found)[2] if found else None


# ------------------------------------------------------------------------------------------- date

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_DATE = re.compile(
    r"(?<![\d./-])(?P<d>\d{1,2})\s?[-./,]\s?(?P<m>\d{1,2})\s?[-./,]\s?(?P<y>(?:19|20)\d{2})(?!\d)"
    r"|(?<!\d)(?P<d2>\d{1,2})\s?(?:st|nd|rd|th)?\s?(?:day of\s)?[ ,.-]*"
    r"(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?[ ,.-]*"
    r"(?P<y2>(?:19|20)\d{2})",
    re.IGNORECASE,
)
_DECIDED = re.compile(
    r"\b(?:announced\s(?:in|on)|announcement|decided\s?on"
    r"|date\s?of\s?(?:judge?ment|order|decision)"
    r"|short\s?order\s?dated)\b",
    re.IGNORECASE,
)
_ORDER_SHEET = re.compile(r"order\s+with\s+signature", re.IGNORECASE)
# "JUDGMENT 11.03.2013": the value column of the heading was read before its labels.
_UNDER_TITLE = re.compile(r"\b(?:JUDGE?MENT|ORDER)\W{0,3}(?=\d)")
_HEARING = re.compile(r"\bdates?\s?[ao]f\s?hearing\b", re.IGNORECASE)
_AFTER_DECIDED, _AFTER_SHEET, _AFTER_TITLE, _AFTER_HEARING = 90, 160, 14, 160
_OTHER_PAPER = re.compile(r"\bdated\W{0,3}$", re.IGNORECASE)  # a letter or order, not this case
_STAMP = re.compile(r"[A-Z]{3}")  # "23 JUN 2021": stamped on the copy, not the decision


def find_date(lines: Sequence[str]) -> date | None:
    """The day of the decision; if that is not printed, the last day of hearing."""
    head = " ".join(lines[:_HEAD_LINES])
    tail = " ".join(lines[-_TAIL_LINES:])
    for text, label, room in (
        (tail, _DECIDED, _AFTER_DECIDED),
        (head, _DECIDED, _AFTER_DECIDED),
        (head, _ORDER_SHEET, _AFTER_SHEET),
        (head, _UNDER_TITLE, _AFTER_TITLE),
    ):
        for match in label.finditer(text):
            after = text[match.end() : match.end() + room]
            if found := next(_dates(after), None):
                # A list of days is a list of hearings: the last one counts.
                return max(_run_of_dates(text[match.end() :]), default=found)
    hearing = _HEARING.search(head)
    if hearing and (days := _run_of_dates(head[hearing.end() :])):
        return max(days)
    return _signed_on(lines[-_TAIL_LINES:])


def _dates(text: str) -> Iterator[date]:
    for match in _DATE.finditer(text):
        if _OTHER_PAPER.search(text[: match.start()]):
            continue
        if match["mon"]:
            parts = int(match["y2"]), _MONTHS.index(match["mon"].lower()) + 1, int(match["d2"])
        else:
            parts = int(match["y"]), int(match["m"]), int(match["d"])
        try:
            yield date(*parts)
        except ValueError:  # a misread digit
            continue


def _run_of_dates(text: str) -> list[date]:
    """Dates that follow each other closely, as in a list of hearing days."""
    days: list[date] = []
    at = 0
    for match in _DATE.finditer(text):
        if match.start() - at > (_AFTER_HEARING if not days else 12):
            break
        if _OTHER_PAPER.search(text[: match.start()]):
            break
        days += _dates(match[0])
        at = match.end()
    return days


def _signed_on(tail: Sequence[str]) -> date | None:
    """A line near the end that holds little else than a date."""
    for line in reversed([text for text in tail if not _STAMP.search(text)]):
        for found in _dates(line):
            if len(_DATE.sub("", line).strip(" .,:")) <= len("Dated at Islamabad"):
                return found
    return None


# --------------------------------------------------------------------------------------- sections

_NUM = (
    r"\d{1,3}(?:\s?-\s?(?=[A-Z]\b)|\s?\((?=[A-Z]\)))?[A-Z]{0,3}\)?(?![\dA-Za-z])"
    r"(?:\s?\(\s?\w{1,4}\s?\))*"
)
_SECTIONS = re.compile(
    rf"(?:\bsections?\b|\bsec\.|\bu/ss?\b|§|\bs\.\s?(?=\d))[\s.]*(?P<list>{_NUM}"
    rf"(?:\s*(?:,|and|&|or|/|read with(?: section)?)\s*{_NUM})*)",
    re.IGNORECASE,
)
_FIRST_NUMBER = re.compile(r"(?P<n>\d{1,3})\s?[-(]?\s?(?P<letters>[A-Z]{0,3})(?![a-z])")
_LAWS: tuple[tuple[LawCode | None, str], ...] = (
    (
        None,
        r"Constitution|Code of|Penal|General Clauses|Finance Act|Workers|Ordinance,? 1979|19[27]\d",
    ),
    (LawCode.INCOME_TAX, r"Income[- ]Tax|Ordinance"),
    (LawCode.SALES_TAX, r"Sales[- ]Tax|Act,? (?:of )?1990"),
    (LawCode.FEDERAL_EXCISE, r"Excise|FEA"),
    (LawCode.CUSTOMS, r"Customs"),
)
_OF_LAW = re.compile(r"^[\s,]*(?:ibid[\s,]*)?(?:of|to)\s+the\s+(?P<name>.{0,60})", re.IGNORECASE)
_MAX_SECTIONS = 30


def count_sections(text: str) -> tuple[SectionCount, ...]:
    """Sections named in the text with their law, most mentioned first."""
    usual = _main_law(text)
    counts: Counter[tuple[LawCode | None, str]] = Counter()
    for match in _SECTIONS.finditer(text):
        law, known = _law_after(text[match.end() : match.end() + 80], usual)
        if not known:
            continue
        for part in re.split(r",|\band\b|&|\bor\b|/|read with(?: section)?", match["list"]):
            if number := _FIRST_NUMBER.search(part.upper()):
                counts[law, number["n"] + _letters(part, number["letters"])] += 1
    return tuple(
        SectionCount(law=law, number=number, count=n)
        for (law, number), n in counts.most_common(_MAX_SECTIONS)
    )


def _letters(part: str, letters: str) -> str:
    """Letters that belong to the number: 122A and 214(C), but not the clause in 177(a)."""
    letters = re.sub(r"^S(?=[A-C]$)", "", letters) if letters != "SA" else ""  # misread (5A)
    return letters if re.search(rf"{letters}(?![a-z])", part) else ""


def _law_after(text: str, usual: LawCode | None) -> tuple[LawCode | None, bool]:
    """The law named after a section, and whether it is one we file sections under."""
    named = _OF_LAW.match(text)
    if named is None:
        return usual, True
    name = named["name"]
    hits = [(m.start(), law) for law, pattern in _LAWS if (m := re.search(pattern, name, re.I))]
    if hits:
        law = min(hits, key=lambda hit: hit[0])[1]
        return law, law is not None
    return usual, True  # "of the Act": the law the case is about


def _main_law(text: str) -> LawCode | None:
    counts = {
        LawCode.INCOME_TAX: len(re.findall(r"Income[- ]Tax", text, re.I)),
        LawCode.SALES_TAX: len(re.findall(r"Sales[- ]Tax", text, re.I)),
        LawCode.FEDERAL_EXCISE: len(re.findall(r"Excise", text, re.I)),
        LawCode.CUSTOMS: len(re.findall(r"Customs", text, re.I)),
    }
    best = max(counts, key=lambda law: counts[law])
    return best if counts[best] else None


# ----------------------------------------------------------------------------------------- topics

# Words that name the topic, and sections of the income tax law that are about nothing else.
_TOPICS: tuple[tuple[CaseTopic, str, frozenset[str]], ...] = (
    (
        CaseTopic.ASSESSMENT,
        r"show[- ]cause|amend(?:ed|ment of|ing)(?: the)? assessment|re-?assess"
        r"|definite information",
        frozenset({"122"}),
    ),
    (CaseTopic.AUDIT, r"\baudit\b", frozenset({"177", "214C"})),
    (
        CaseTopic.RECOVERY,
        r"recovery (?:of|proceeding|notice)|attach(?:ed|ment|ing)|coercive",
        frozenset({"138", "140"}),
    ),
    (CaseTopic.UNEXPLAINED_INCOME, r"unexplained (?:income|investment|asset)", frozenset({"111"})),
    (CaseTopic.PENALTIES, r"penalt(?:y|ies)|default surcharge", frozenset({"182"})),
    (CaseTopic.RECTIFICATION, r"rectif(?:y|ication|ied)|mistake apparent", frozenset({"221"})),
    (
        CaseTopic.APPEALS,
        r"alternat(?:e|ive) remed(?:y|ies)|efficacious remedy|exhaust"
        r"|dispute resolution",
        frozenset({"134A"}),
    ),
    (
        CaseTopic.JURISDICTION,
        r"delegat(?:ed|ion)|transfer of jurisdiction|without jurisdiction"
        r"|conferment",
        frozenset({"208", "209", "210"}),
    ),
    (
        CaseTopic.CONSTITUTIONALITY,
        r"ultra[- ]vires|unconstitutional|\bvires\b|Legislative List"
        r"|struck down|read(?:ing)? down",
        frozenset(),
    ),
    (CaseTopic.EXEMPTIONS, r"exempt(?:ion|ed)?\b|zero[- ]rat|non-?profit", frozenset({"159"})),
    (
        CaseTopic.DEDUCTIONS,
        r"inadmissible|admissible (?:deduction|expense)|deductions? not allowed"
        r"|gratuity fund",
        frozenset({"20", "21"}),
    ),
    (CaseTopic.WITHHOLDING, r"withh[eo]ld(?:ing)?|deducted at source", frozenset({"236M", "153"})),
    (CaseTopic.MINIMUM_TAX, r"minimum tax|turnover", frozenset({"113"})),
    (CaseTopic.SUPER_TAX, r"super[- ]tax", frozenset({"4B", "4C"})),
    (
        CaseTopic.DEEMED_INCOME,
        r"deemed income|immovable propert(?:y|ies)|farm ?house",
        frozenset({"7E"}),
    ),
    (
        CaseTopic.INTERNATIONAL,
        r"double tax|tax treat(?:y|ies)|Contracting State|foreign source",
        frozenset({"107"}),
    ),
    (
        CaseTopic.INPUT_TAX,
        r"input tax|fake invoice|flying invoice|blacklist|refund claim",
        frozenset(),
    ),
    (CaseTopic.FURTHER_AND_EXTRA_TAX, r"further tax|extra tax", frozenset()),
    (
        CaseTopic.REGISTRATION,
        r"tier-? ?1|point of sale|\bPOS\b|(?:required|liable) to be registered"
        r"|compulsory registration",
        frozenset(),
    ),
)
_TOPIC_WORDS = tuple((t, re.compile(p, re.IGNORECASE), s) for t, p, s in _TOPICS)
_MIN_MENTIONS = 3
_SHARE_OF_TOP = 0.4
_MAX_TOPICS = 3


def find_topics(text: str, sections: Sequence[SectionCount]) -> tuple[CaseTopic, ...]:
    """At most three topics, strongest first: those the judgment keeps coming back to."""
    income_tax = {s.number: s.count for s in sections if s.law is LawCode.INCOME_TAX}
    scores = {
        topic: len(words.findall(text)) + sum(income_tax.get(n, 0) for n in own)
        for topic, words, own in _TOPIC_WORDS
    }
    top = max(scores.values())
    enough = max(min(_MIN_MENTIONS, top), _SHARE_OF_TOP * top, 1)
    # Whether a law is valid is argued beside the tax itself, so it need not come close to the top.
    chosen = {t for t in scores if scores[t] >= enough}
    if scores[CaseTopic.CONSTITUTIONALITY] >= _MIN_MENTIONS:
        chosen.add(CaseTopic.CONSTITUTIONALITY)
    ranked = sorted(chosen, key=lambda t: -scores[t])
    return tuple(ranked[:_MAX_TOPICS])
