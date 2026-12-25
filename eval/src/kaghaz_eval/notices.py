"""Made-up FBR notices with known answers, for measuring masking and extraction.

Every person, firm, address and number is invented: identifiers start with zeros, which no real
one does. The wording follows the kinds of notice the tax laws describe, not any real notice.

``dev`` notices may be looked at while writing rules and prompts. ``holdout`` notices use other
layouts and names, and are only for the final measurement. ``hard`` notices are ``dev`` letters
that also mention people and places in running text, without any label or title.
"""

import json
import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

Split = Literal["dev", "holdout", "hard", "hard_holdout"]
PiiKind = Literal["NAME", "ADDRESS", "CNIC", "NTN", "STRN", "PHONE", "EMAIL", "IBAN"]


class PiiItem(BaseModel):
    """One piece of personal data that must not reach a model."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: PiiKind
    value: str


class ExpectedFields(BaseModel):
    """What a careful reader takes from the notice."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    notice_type: str
    law: str
    section_invoked: list[str]
    tax_year: int | None
    issue_date: date
    deadline: date
    amount_demanded_pkr: int | None
    documents_requested: list[str]  # one telling word per document


class NoticeCase(BaseModel):
    """A notice as lines of text, with its personal data and its fields."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    split: Split
    language: Literal["en", "ur"]
    text: str
    pii: list[PiiItem]
    expected: ExpectedFields


def load_notices(path: Path) -> list[NoticeCase]:
    """Read the committed notices."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [NoticeCase.model_validate(json.loads(line)) for line in lines if line.strip()]


@dataclass(frozen=True, slots=True)
class _Person:
    name: str
    father: str
    firm: str | None
    street: str
    area: str
    city: str
    cnic: str
    ntn: str
    strn: str
    phone: str
    email: str
    iban: str
    officer: str


@dataclass(frozen=True, slots=True)
class _Facts:
    issued: date
    due: date
    days: int
    year: int
    amount: int


@dataclass(frozen=True, slots=True)
class _Kind:
    """One kind of notice: what it asks, and its answers."""

    notice_type: str
    law: str
    sections: tuple[str, ...]
    subject: str
    body: tuple[str, ...]  # may use {year}, {amount}, {due}, {days}, {section}
    documents: tuple[tuple[str, str], ...] = ()  # printed text, telling word
    has_amount: bool = False


_NAMES: dict[Split, tuple[str, ...]] = {
    "dev": (
        "Bilal Ahmed Qureshi", "Sadia Noreen", "Muhammad Usman Tariq", "Hina Javed Malik",
        "Kashif Mehmood", "Farhan Ali Shah", "Zubaida Khatoon", "Imran Sarwar",
    ),
    "holdout": (
        "Rizwan Haider Bukhari", "Ayesha Siddiqa Lodhi", "Tahir Nawaz", "Naveed ul Hassan",
        "Mehwish Iqbal Butt", "Shahzad Akram Cheema", "Gul Zaman Khattak", "Rukhsana Parveen",
    ),
}  # fmt: skip
_FATHERS: dict[Split, tuple[str, ...]] = {
    "dev": ("Ghulam Rasool", "Abdul Waheed", "Nazir Hussain", "Riaz ud Din"),
    "holdout": ("Allah Ditta", "Fazal Karim", "Sardar Khan Mengal", "Yaqoob Masih"),
}
_FIRMS: dict[Split, tuple[str | None, ...]] = {
    "dev": ("Test Star Traders", None, "Example Textile Mills (Pvt) Ltd", None, "Demo Foods"),
    "holdout": (None, "Sample Gulberg Electronics", "Mock Indus Logistics (Private) Limited", None),
}
_OFFICERS: dict[Split, tuple[str, ...]] = {
    "dev": ("Asim Raza", "Nadia Rehman", "Waqar Yousaf Zaidi"),
    "holdout": ("Junaid Afzal Mirza", "Saima Gillani", "Hamid Latif"),
}
_PLACES: dict[Split, tuple[tuple[str, str, str], ...]] = {
    "dev": (
        ("House No. 12, Street 4", "Model Colony", "Lahore"),
        ("Shop No. 7-B, Main Bazaar", "Satellite Town", "Rawalpindi"),
        ("Plot 88, Sector 15", "Korangi Industrial Area", "Karachi"),
        ("Flat 3, Al-Noor Heights", "Block 13-D, Gulshan-e-Iqbal", "Karachi"),
    ),
    "holdout": (
        ("H. No. 451/C, Gali Lohar Wali", "Mohallah Islampura", "Faisalabad"),
        ("Office # 210, 2nd Floor, Zaman Plaza", "Saddar Road", "Peshawar"),
        ("Chak No. 77 GB", "Tehsil Jaranwala", "Faisalabad"),
        ("Suite 5, Kohsar Arcade", "F-10 Markaz", "Islamabad"),
    ),
}

_KINDS: tuple[_Kind, ...] = (
    _Kind(
        "return_not_filed", "income_tax", ("114(4)",),
        "Notice to file return of income for tax year {year}",
        (
            "Whereas you were required to furnish a return of income for the tax year {year} and "
            "have failed to do so by the due date.",
            "You are hereby required under section 114(4) of the Income Tax Ordinance, 2001 to "
            "furnish the return along with your wealth statement {due}.",
        ),
        (("wealth statement", "wealth"),),
    ),
    _Kind(
        "amendment_show_cause", "income_tax", ("122(9)", "122(5A)"),
        "Show cause notice for amendment of assessment, tax year {year}",
        (
            "Examination of your deemed assessment for the tax year {year} shows that expenses of "
            "Rs. {amount} were claimed without evidence. The assessment is therefore erroneous "
            "and prejudicial to the interest of revenue.",
            "You are given an opportunity under section 122(9) of the Income Tax Ordinance, 2001 "
            "to explain why the assessment should not be amended under section 122(5A). Your "
            "written reply must reach this office {due}.",
        ),
        (("ledger of expenses", "ledger"), ("bank statements", "bank")),
    ),
    _Kind(
        "information_request", "income_tax", ("176",),
        "Requisition of information, tax year {year}",
        (
            "In exercise of the powers conferred by section 176 of the Income Tax Ordinance, 2001 "
            "you are required to provide the following for the tax year {year} {due}.",
        ),
        (
            ("bank statements of all accounts", "bank"),
            ("copies of property purchase deeds", "deed"),
            ("utility bills", "utility"),
        ),
    ),
    _Kind(
        "audit", "income_tax", ("177(1)",),
        "Selection for audit, tax year {year}",
        (
            "Your case has been selected for audit of income tax affairs for the tax year {year} "
            "under section 177(1) of the Income Tax Ordinance, 2001.",
            "You are requested to produce the record listed below {due}.",
        ),
        (
            ("books of account", "books"),
            ("purchase and sale invoices", "invoice"),
            ("stock register", "stock"),
        ),
    ),
    _Kind(
        "recovery", "income_tax", ("138(1)", "137(2)"),
        "Notice for recovery of outstanding tax, tax year {year}",
        (
            "Income tax of Rs. {amount} for the tax year {year}, payable under section 137(2) of "
            "the Income Tax Ordinance, 2001, is still outstanding against you.",
            "You are required under section 138(1) to pay the said amount {due}, failing which it "
            "will be recovered by attachment of your bank accounts and property.",
        ),
        has_amount=True,
    ),
    _Kind(
        "penalty", "income_tax", ("182(1)",),
        "Show cause notice for penalty, tax year {year}",
        (
            "You did not file the statement due for the tax year {year}. This is an offence under "
            "section 182(1) of the Income Tax Ordinance, 2001 and attracts a penalty of "
            "Rs. {amount}.",
            "Please explain in writing {due} why the said penalty should not be imposed.",
        ),
        has_amount=True,
    ),
    _Kind(
        "withholding_default", "income_tax", ("161(1)",),
        "Default in deduction of tax, tax year {year}",
        (
            "It is noticed that tax of Rs. {amount} was not deducted from payments made to "
            "suppliers during the tax year {year}.",
            "You are called upon under section 161(1) of the Income Tax Ordinance, 2001 to show "
            "cause {due} why this amount should not be recovered from you personally.",
        ),
        (("reconciliation of payments to suppliers", "reconciliation"),),
        has_amount=True,
    ),
    _Kind(
        "sales_tax_assessment", "sales_tax", ("11E",),
        "Show cause notice: short payment of sales tax",
        (
            "Scrutiny of your sales tax returns for the tax period falling in tax year {year} "
            "shows sales tax of Rs. {amount} short paid.",
            "You are asked to show cause {due} why the said amount should not be assessed and "
            "recovered under section 11E of the Sales Tax Act, 1990.",
        ),
        (("sales tax invoices", "invoice"),),
        has_amount=True,
    ),
)  # fmt: skip


def make_notices(seed: int = 8, per_split: int = 25) -> list[NoticeCase]:
    """The same notices for the same seed. The last three of each split are in Urdu."""
    cases: list[NoticeCase] = []
    splits: tuple[Split, ...] = ("dev", "holdout")
    for split in splits:
        rng = random.Random(f"{seed}-{split}")  # noqa: S311  # reason: test data, not security
        for n in range(per_split):
            person, facts = _person(rng, split, n), _facts(rng)
            kind = _KINDS[n % len(_KINDS)]
            stated = rng.random() < 0.6  # noqa: PLR2004  # reason: share of printed due dates
            urdu = n >= per_split - 3
            layouts = _LAYOUTS[split]
            write = _urdu if urdu else layouts[n % len(layouts)]
            kind = _KINDS[(0, 4, 2)[n - per_split]] if urdu else kind
            text = write(person, facts, kind, stated)
            expected = _expected(kind, facts)
            if urdu:
                words = _URDU_DOCUMENTS[kind.notice_type]
                expected = expected.model_copy(update={"documents_requested": words})
            cases.append(
                NoticeCase(
                    id=f"{split}-{n + 1:02}",
                    split=split,
                    language="ur" if urdu else "en",
                    text=text,
                    pii=_labels(person, text),
                    expected=expected,
                )
            )
    return cases


_MENTIONS = (
    ("During the hearing, {} stated that no books were kept.", "Kamran Shafi"),
    ("The plot was purchased from {} in cash.", "Nasreen Akhtar"),
    ("According to the bank, {} operates the account jointly with you.", "Waleed Anwar Gondal"),
    ("Rent was paid to {} without deduction of tax.", "Shaista Bano"),
    ("The invoices of {} could not be verified.", "Crescent Moon Fabrics"),
)
_LOOSE_PLACES = ("near Jamia Masjid, Gulshan Ravi", "opposite City School, Wapda Town")
_NEW_MENTIONS = (
    ("Your brother Shehzad Mirza also holds shares in the business.", "Shehzad Mirza"),
    ("Gifts from Rukhsana Yasmeen were not declared.", "Rukhsana Yasmeen"),
    ("A loan was taken from Zubair Khattak on 3 March.", "Zubair Khattak"),
    ("Goods were supplied by Blue Falcon Chemicals.", "Blue Falcon Chemicals"),
    ("Information was received that Parveen Kausar is your tenant.", "Parveen Kausar"),
    ("The vehicle is registered in the name of Hamza Lodhi.", "Hamza Lodhi"),
    ("Tariq Jamil Awan and you are partners in this venture.", "Tariq Jamil Awan"),
)
_NEW_PLACES = (
    "The godown behind Ghala Mandi, Satiana was not disclosed.",
    "You own a farm close to Head Marala, Sambrial.",
)
_URDU_MENTIONS = (
    ("پلاٹ شہزاد مرزا سے خریدا گیا۔", "شہزاد مرزا"),
    ("کرایہ رخسانہ یاسمین کو ادا کیا گیا۔", "رخسانہ یاسمین"),
    ("بینک کے مطابق زبیر خٹک بھی کھاتہ چلاتے ہیں۔", "زبیر خٹک"),
)


def make_hard_holdout_notices() -> list[NoticeCase]:
    """New people, places and sentences on ``holdout`` letters: only for the final measurement."""
    letters = [c for c in make_notices() if c.split == "holdout"]
    english, urdu = letters[: len(_NEW_MENTIONS)], letters[-len(_URDU_MENTIONS) :]
    cases = []
    for n, (case, (sentence, name)) in enumerate(
        zip([*english, *urdu], [*_NEW_MENTIONS, *_URDU_MENTIONS], strict=True)
    ):
        items, extra = [PiiItem(kind="NAME", value=name)], sentence
        if case.language == "en":
            line = _NEW_PLACES[n % len(_NEW_PLACES)]
            place = re.search(r"(?:behind|close to) \w+ \w+, \w+", line)
            assert place  # noqa: S101  # reason: fixed text above
            items.append(PiiItem(kind="ADDRESS", value=place[0]))
            extra += "\n" + line
        cases.append(_with_mention(case, f"hardnew-{n + 1:02}", "hard_holdout", extra, items))
    return cases


def _with_mention(
    case: NoticeCase, case_id: str, split: Split, extra: str, items: list[PiiItem]
) -> NoticeCase:
    """The letter with extra sentences in the middle, where running text belongs."""
    lines = case.text.split("\n")
    middle = next(
        n for n, line in enumerate(lines) if n >= len(lines) // 2 and line.endswith((".", "۔"))
    )
    text = "\n".join([*lines[: middle + 1], extra, *lines[middle + 1 :]])
    changes = {"id": case_id, "split": split, "text": text, "pii": [*case.pii, *items]}
    return case.model_copy(update=changes)


def make_hard_notices(count: int = 10) -> list[NoticeCase]:
    """Letters that mention other people without a label: the known weak spot of rules."""
    cases = []
    for n, case in enumerate(c for c in make_notices() if c.id < f"dev-{count + 1:02}"):
        sentence, name = _MENTIONS[n % len(_MENTIONS)]
        place = _LOOSE_PLACES[n % len(_LOOSE_PLACES)]
        extra = f"{sentence.format(name)}\nThe business is run {place}."
        head, _, tail = case.text.rpartition("\n")
        before, _, officer = head.rpartition("\n")
        items = [PiiItem(kind="NAME", value=name), PiiItem(kind="ADDRESS", value=place)]
        cases.append(
            case.model_copy(
                update={
                    "id": f"hard-{n + 1:02}",
                    "split": "hard",
                    "text": f"{before}\n{extra}\n{officer}\n{tail}",
                    "pii": [*case.pii, *items],
                }
            )
        )
    return cases


def _person(rng: random.Random, split: Split, n: int) -> _Person:
    street, area, city = rng.choice(_PLACES[split])
    number = f"{n + 1:03}{len(split)}"
    name = _NAMES[split][n % len(_NAMES[split])]
    return _Person(
        name=name,
        father=rng.choice(_FATHERS[split]),
        firm=_FIRMS[split][n % len(_FIRMS[split])],
        street=street,
        area=area,
        city=city,
        cnic=f"00000-000{number}-{n % 10}",
        ntn=f"000{number}-{n % 10}",
        strn=f"00-00-{number}-000-{n % 100:02}",
        phone=rng.choice((f"0300-000{number}", f"+92 300 000{number}", f"0300000{number}")),
        email=f"{name.split()[0].lower()}{n}@example.com",
        iban=f"PK00TEST000000000000{number}",
        officer=rng.choice(_OFFICERS[split]),
    )


def _facts(rng: random.Random) -> _Facts:
    issued = date(2025, 8, 1) + timedelta(days=rng.randrange(420))
    days = rng.choice((7, 10, 15, 21, 30))
    amount = rng.randrange(25, 9_000) * 1_000 + rng.choice((0, 0, 450))
    year = rng.choice((2022, 2023, 2024, 2025))
    return _Facts(issued, issued + timedelta(days=days), days, year, amount)


def _expected(kind: _Kind, facts: _Facts) -> ExpectedFields:
    return ExpectedFields(
        notice_type=kind.notice_type,
        law=kind.law,
        section_invoked=sorted(kind.sections),
        tax_year=facts.year,
        issue_date=facts.issued,
        deadline=facts.due,
        amount_demanded_pkr=facts.amount if kind.has_amount else None,
        documents_requested=[word for _, word in kind.documents],
    )


def _labels(person: _Person, text: str) -> list[PiiItem]:
    """Every value that really appears in this notice."""
    values: list[tuple[PiiKind, str | None]] = [
        ("NAME", person.name), ("NAME", person.father), ("NAME", person.firm),
        ("NAME", person.officer), ("ADDRESS", person.street), ("ADDRESS", person.area),
        ("CNIC", person.cnic), ("CNIC", person.cnic.replace("-", "")), ("NTN", person.ntn),
        ("STRN", person.strn), ("PHONE", person.phone), ("EMAIL", person.email),
        ("IBAN", person.iban),
    ]  # fmt: skip
    values += [("NAME", name) for group in _URDU_NAMES.values() for name in group[0]]
    return [
        PiiItem(kind=k, value=v)
        for k, v in values
        if v and re.search(rf"(?<![\w-]){re.escape(v)}(?![\w-])", text, re.IGNORECASE)
    ]


def _body(kind: _Kind, facts: _Facts, due: str) -> str:
    text = "\n".join(kind.body).format(
        year=facts.year, amount=f"{facts.amount:,}", due=due, days=facts.days
    )
    if kind.documents:
        text += "\nDocuments required:\n" + "\n".join(
            f"{i}. {doc}" for i, (doc, _) in enumerate(kind.documents, start=1)
        )
    return text


def _due(facts: _Facts, printed: str, *, stated: bool) -> str:
    if stated:
        return f"on or before {printed}"
    return f"within {facts.days} days of the date of this notice"


# ------------------------------------------------------------------ layouts: dev


def _dev_form(p: _Person, f: _Facts, k: _Kind, stated: bool) -> str:
    due = _due(f, f"{f.due:%d-%m-%Y}", stated=stated)
    return f"""GOVERNMENT OF PAKISTAN
FEDERAL BOARD OF REVENUE
Regional Tax Office, {p.city}
Name: {p.firm or p.name}
Father's Name: {p.father}
CNIC: {p.cnic}
NTN: {p.ntn}
Address: {p.street}, {p.area}, {p.city}
Contact No: {p.phone}
Email: {p.email}
Date: {f.issued:%d-%m-%Y}
Subject: {k.subject.format(year=f.year)}
{_body(k, f, due)}
{p.officer}
Deputy Commissioner Inland Revenue"""


def _dev_letter(p: _Person, f: _Facts, k: _Kind, stated: bool) -> str:
    due = _due(f, f"{f.due:%d %B %Y}", stated=stated)
    firm = f"M/s {p.firm},\n" if p.firm else ""
    return f"""OFFICE OF THE COMMISSIONER INLAND REVENUE
Zone-II, {p.city}
No. DCIR/Unit-04/{f.year}/118                         Dated: {f.issued:%d %B %Y}
To,
Mr./Ms. {p.name},
{firm}{p.street},
{p.area}, {p.city}.
NTN {p.ntn}
SUBJECT: {k.subject.format(year=f.year).upper()}
Dear {p.name.split()[-1]},
{_body(k, f, due)}
({p.officer})
Assistant Commissioner Inland Revenue"""


def _dev_order(p: _Person, f: _Facts, k: _Kind, stated: bool) -> str:
    due = _due(f, f"{f.due:%d.%m.%Y}", stated=stated)
    return f"""LARGE TAXPAYERS OFFICE {p.city.upper()}
Taxpayer: {p.name.upper()} S/O {p.father.upper()}
Registration No. {p.cnic.replace("-", "")}
Business Address: {p.street}, {p.area}, {p.city}
Issue Date: {f.issued:%d.%m.%Y}
{k.subject.format(year=f.year)}
{_body(k, f, due)}
The amount may be deposited through PSID. Refunds, if any, go to IBAN {p.iban}.
Mr. {p.name} may appear in person or through an authorised representative.
Sd/- {p.officer}, Officer Inland Revenue"""


# ------------------------------------------------------------------ layouts: holdout


def _held_table(p: _Person, f: _Facts, k: _Kind, stated: bool) -> str:
    due = _due(f, f"{f.due:%d-%b-%Y}", stated=stated)
    return f"""Corporate Tax Office
{p.city}
Taxpayer's Name {p.firm or p.name}
Reg. No. {p.ntn}  STRN {p.strn}
Tax Year {f.year}
Principal Officer {p.name}
Registered Office {p.street}, {p.area}, {p.city}
Cell {p.phone}
Issued on {f.issued:%d-%b-%Y}
RE: {k.subject.format(year=f.year)}
{_body(k, f, due)}
Digitally signed by {p.officer}
Commissioner Inland Revenue (Enforcement)"""


def _held_prose(p: _Person, f: _Facts, k: _Kind, stated: bool) -> str:
    due = _due(f, f"{f.due:%B %d, %Y}", stated=stated)
    whose = f", proprietor of {p.firm}," if p.firm else ""
    return f"""BEFORE THE DEPUTY COMMISSIONER INLAND REVENUE, {p.city.upper()}
Notice dated {f.issued:%B %d, %Y}
{k.subject.format(year=f.year)}
This notice is served on {p.name} son/daughter of {p.father}, holder of CNIC {p.cnic}{whose}
resident of {p.street}, {p.area}, {p.city}.
{_body(k, f, due)}
A copy has been sent to {p.email}. {p.name.split()[0]} may also call the help desk.
Given under my hand and seal.
{p.officer}
DCIR, Unit-09"""


def _held_iris(p: _Person, f: _Facts, k: _Kind, stated: bool) -> str:
    due = _due(f, f"{f.due:%d/%m/%Y}", stated=stated)
    return f"""IRIS - Notice Preview
From: {p.officer} (Inland Revenue Officer)
To: {p.name}
{p.street}
{p.area}
{p.city}
CNIC/NTN {p.cnic.replace("-", "")}
Document Date {f.issued:%d/%m/%Y}
{k.subject.format(year=f.year)}
Respected {p.name.split()[0]} Sahib,
{_body(k, f, due)}
Payments made from account {p.iban} have been noted.
For queries: {p.phone}"""


_URDU_BODY = {
    "return_not_filed": "آپ نے ٹیکس سال {year} کا گوشوارہ جمع نہیں کرایا۔ انکم ٹیکس آرڈیننس 2001 کی "
    "دفعہ 114(4) کے تحت آپ کو ہدایت کی جاتی ہے کہ گوشوارہ اور ویلتھ اسٹیٹمنٹ {due} جمع کرائیں۔",
    "recovery": "ٹیکس سال {year} کا انکم ٹیکس مبلغ {amount} روپے، جو انکم ٹیکس آرڈیننس 2001 کی دفعہ 137(2) "
    "کے تحت واجب الادا ہے، تاحال ادا نہیں ہوا۔ دفعہ 138(1) کے تحت یہ رقم {due} ادا کریں۔",
    "information_request": "انکم ٹیکس آرڈیننس 2001 کی دفعہ 176 کے تحت ٹیکس سال {year} کے لیے درج ذیل "
    "دستاویزات {due} فراہم کریں: بینک اسٹیٹمنٹ، جائیداد کی رجسٹری، یوٹیلیٹی بل۔",
}
_URDU_DOCUMENTS = {
    "return_not_filed": ["wealth"],
    "recovery": [],
    "information_request": ["bank", "regist", "utilit"],
}
_URDU_NAMES: dict[Split, tuple[tuple[str, str, str], ...]] = {
    "dev": (("محمد عثمان طارق", "عبدالوحید", "عاصم رضا"),),
    "holdout": (("رضوان حیدر بخاری", "فضل کریم", "حامد لطیف"),),
}


def _urdu(p: _Person, f: _Facts, k: _Kind, stated: bool) -> str:
    split: Split = "dev" if p.name in _NAMES["dev"] else "holdout"
    name, father, officer = _URDU_NAMES[split][0]
    due = f"{f.due:%d-%m-%Y} تک" if stated else f"اس نوٹس کی تاریخ سے {f.days} دن کے اندر"
    body = _URDU_BODY[k.notice_type].format(year=f.year, amount=f"{f.amount:,}", due=due)
    intro = (
        f"نام: {name} ولد {father}\nشناختی کارڈ نمبر: {p.cnic}"
        if split == "dev"
        else f"بنام جناب {name} صاحب\nولدیت: {father}\nشناختی کارڈ {p.cnic}"
    )
    return f"""فیڈرل بورڈ آف ریونیو
ریجنل ٹیکس آفس
{intro}
تاریخ: {f.issued:%d-%m-%Y}
{body}
{officer}
ڈپٹی کمشنر ان لینڈ ریونیو"""


_Layout = Callable[[_Person, _Facts, _Kind, bool], str]
_LAYOUTS: dict[Split, Sequence[_Layout]] = {
    "dev": (_dev_form, _dev_letter, _dev_order),
    "holdout": (_held_table, _held_prose, _held_iris),
}
