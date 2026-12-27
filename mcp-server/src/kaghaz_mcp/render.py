"""Turns what the API returns into text for the model that asked.

Printed text goes between ``<document>`` tags and cannot open or close one, so the reader can tell
the words of a document from the words of Kaghaz.
"""

from collections.abc import Sequence

from kaghaz_mcp.client import CourtRuling, Law, Notice, Notices


def law_text(law: Law, *, nothing: str) -> str:
    """Passages with their pages, after any warning that a court struck the law down."""
    year = f"Tax year {law.tax_year}"
    if law.tax_year_assumed:
        year += " (no year was given, so this is the current one: say so in the answer)"
    parts = [*_rulings(law.court_rulings), f"{year}."]
    if not law.passages:
        parts.append(nothing)
    for number, passage in enumerate(law.passages, start=1):
        pages = (
            f"page {passage.page_start}"
            if passage.page_start == passage.page_end
            else f"pages {passage.page_start}-{passage.page_end}"
        )
        parts.append(_document(f"[{number}] {passage.document_title}, {pages}", passage.text))
        if passage.later_amendments:
            parts.append(f"[{number}] was amended later: {'; '.join(passage.later_amendments)}.")
    if law.more:
        parts.append("The section goes on. Ask for one subsection, such as 153(1), to read more.")
    return "\n\n".join([*parts, law.disclaimer])


def notices_text(notices: Notices) -> str:
    """The list to choose from."""
    if not notices.items:
        return "There are no notices in Kaghaz yet."
    rows = [
        f"- {n.id}: added {n.created_at[:10]}, {n.status}"
        + (f", {n.risk_level} risk" if n.risk_level else "")
        for n in notices.items
    ]
    return "\n".join(
        ["The newest notices. Call explain_notice again with one of these ids.", *rows]
    )


def notice_text(notice: Notice) -> str:
    """The fields, the explanation, and how much time is left."""
    f = notice.fields
    rows = [
        ("Type", f.notice_type.replace("_", " ")),
        ("Law", f.law.replace("_", " ")),
        ("Office", f.issuing_office),
        ("Sections named", ", ".join(f.section_invoked)),
        ("Tax year", f.tax_year),
        ("Date", f.issue_date),
        ("Deadline", f.deadline),
        ("Amount demanded (PKR)", f.amount_demanded_pkr),
        ("Required", "; ".join(f.required_actions)),
        ("Documents requested", "; ".join(f.documents_requested)),
    ]
    reading = "\n".join(f"{name}: {value or 'not stated'}" for name, value in rows)
    parts = [*_rulings(notice.court_rulings), _document("What the notice says", reading)]
    if notice.days_left is not None:
        parts.append(_time_left(notice))
    if f.not_confirmed:
        parts.append(f"Could not be confirmed in the notice: {', '.join(f.not_confirmed)}.")
    if notice.truncated:
        parts.append("The notice was too long to read completely.")
    if notice.explanation:
        title = f"Explanation, from the law of tax year {notice.law_tax_year}"
        parts.append(_document(title, "\n".join(notice.explanation)))
    parts.append("Placeholders such as [NAME_1] stand for personal details that Kaghaz hides.")
    return "\n\n".join([*parts, notice.disclaimer])


def _time_left(notice: Notice) -> str:
    left = notice.days_left or 0
    text = f"{left} days are left" if left >= 0 else f"The deadline passed {-left} days ago"
    if notice.fields.deadline_counted:
        text += ", counted from the date of the notice; the law may count from its receipt"
    return f"{text} (today is {notice.today})."


def _rulings(rulings: Sequence[CourtRuling]) -> list[str]:
    return [
        f"WARNING, tell the user first: {r.text} ({r.source_url}, page {r.page})" for r in rulings
    ]


def _document(title: str, text: str) -> str:
    return f"{_as_data(title)}\n<document>\n{_as_data(text)}\n</document>"


def _as_data(text: str) -> str:
    return text.replace("<", "&lt;")
