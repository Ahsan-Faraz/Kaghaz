"""Field-level accuracy on synthetic notices."""

from kaghaz.modules.notices.schemas import NoticeFields
from kaghaz_eval.notices import ExpectedFields

FIELDS = (
    "notice_type",
    "law",
    "section_invoked",
    "tax_year",
    "issue_date",
    "deadline",
    "amount_demanded_pkr",
    "documents_requested",
)


def score_fields(expected: ExpectedFields, found: NoticeFields) -> dict[str, bool]:
    """Which fields are right.

    Every field must match exactly, except documents: each one asked for must be in the list,
    recognised by one telling word. Extra documents are not counted as a mistake.
    """
    documents = " | ".join(found.documents_requested).casefold()
    amount = found.amount_demanded_pkr
    return {
        "notice_type": found.notice_type.value == expected.notice_type,
        "law": found.law == expected.law,
        "section_invoked": sorted(found.section_invoked) == sorted(expected.section_invoked),
        "tax_year": found.tax_year == expected.tax_year,
        "issue_date": found.issue_date == expected.issue_date,
        "deadline": found.deadline == expected.deadline,
        "amount_demanded_pkr": amount == expected.amount_demanded_pkr,
        "documents_requested": all(word in documents for word in expected.documents_requested),
    }
