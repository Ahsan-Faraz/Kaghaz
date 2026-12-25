"""Draft reply to a notice, from a fixed template.

No model writes it: a reply to the tax authority must not state facts nobody checked, so
everything only the taxpayer knows is left as a blank to fill in.
"""

from datetime import date

from kaghaz.modules.notices.schemas import Law, NoticeFields, NoticeType

BANNER = "DRAFT - REVIEW BEFORE SENDING"
_LAWS: dict[Law, str] = {
    "income_tax": "Income Tax Ordinance, 2001",
    "sales_tax": "Sales Tax Act, 1990",
    "federal_excise": "Federal Excise Act, 2005",
    "customs": "Customs Act, 1969",
    "other": "law named in the notice",
}
_BODY: dict[NoticeType, str] = {
    NoticeType.RETURN_NOT_FILED: (
        "The return asked for [has been filed on ____ / will be filed by ____]. "
        "[If you think no return was due, explain why.]"
    ),
    NoticeType.AMENDMENT_SHOW_CAUSE: (
        "We do not agree with the proposed amendment for the following reasons:\n"
        "[Answer each point of the notice, and name the document that proves it.]"
    ),
    NoticeType.INFORMATION_REQUEST: "The information asked for is enclosed as listed below.",
    NoticeType.AUDIT: "The records asked for are [enclosed / ready for inspection on ____].",
    NoticeType.RECOVERY: (
        "[The amount was paid on ____, proof enclosed / An appeal was filed on ____ / "
        "We request payment in instalments because ____.]"
    ),
    NoticeType.PENALTY: (
        "We request that no penalty be imposed for the following reasons:\n"
        "[Explain what happened, and name the document that proves it.]"
    ),
    NoticeType.WITHHOLDING_DEFAULT: (
        "[The tax was deducted and deposited on ____, proof enclosed / "
        "No tax had to be deducted because ____.]"
    ),
    NoticeType.SALES_TAX_ASSESSMENT: (
        "We do not agree that sales tax was short paid, for the following reasons:\n"
        "[Answer each point of the notice, and name the invoice or return that proves it.]"
    ),
    NoticeType.OTHER: "[Write your answer to each point of the notice.]",
}


def draft_reply(fields: NoticeFields) -> str:
    """Write the reply in English, the language FBR offices are written to.

    Args:
        fields: Checked fields of the notice, already unmasked for the owner.

    Returns:
        Plain text that starts and ends with a warning that it is a draft.
    """
    sections = ", ".join(fields.section_invoked)
    under = f" under section {sections} of the {_LAWS[fields.law]}" if sections else ""
    year = f", tax year {fields.tax_year}" if fields.tax_year else ""
    parts = [
        BANNER,
        f"Date: ____\n\nTo\n{fields.issuing_office or '[Office that sent the notice]'}",
        f"Subject: Reply to your notice{under}{year}",
        "Respected Sir/Madam,",
        f"We refer to your notice dated {_day(fields.issue_date)}{under}.",
        _BODY[fields.notice_type],
    ]
    if fields.documents_requested:
        listed = "\n".join(f"{n}. {d}" for n, d in enumerate(fields.documents_requested, start=1))
        parts.append(
            f"Documents asked for in the notice [remove any you do not enclose]:\n{listed}"
        )
    parts += [
        "We request an opportunity of being heard before any order is passed.",
        "Yours faithfully,\n\n[Name, CNIC/NTN and signature]",
        f"{BANNER}. General information only, not legal or tax advice. "
        "Have a qualified tax advisor check this reply.",
    ]
    return "\n\n".join(parts)


def _day(day: date | None) -> str:
    return f"{day:%d-%m-%Y}" if day else "____"
