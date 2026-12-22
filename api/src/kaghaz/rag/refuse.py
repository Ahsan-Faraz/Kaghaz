"""What to say when there is no trustworthy answer."""

from kaghaz.core.types import TaxYear
from kaghaz.rag.language import Language
from kaghaz.rag.schemas import RefusalReason

_MAX_SUGGESTION = 200

_NO_LAW: dict[Language, str] = {
    "en": "I do not have the law for tax year {year}. Do you want the answer for another year?",
    "ur": "میرے پاس ٹیکس سال {year} کا قانون موجود نہیں۔ کیا آپ کسی اور سال کا جواب چاہتے ہیں؟",  # noqa: RUF001
    "roman_ur": "Mere paas tax year {year} ka qanoon nahi hai. Kya aap kisi aur saal ka jawab "
    "chahte hain?",
}
_NO_EVIDENCE: dict[Language, str] = {
    "en": "I could not find enough in the law for tax year {year} to answer this. Which tax, "
    "section or transaction is it about?",
    "ur": "ٹیکس سال {year} کے قانون میں مجھے اس کا قابلِ اعتماد جواب نہیں ملا۔ یہ کس ٹیکس، دفعہ "  # noqa: RUF001
    "یا لین دین کے بارے میں ہے؟",
    "roman_ur": "Tax year {year} ke qanoon mein mujhe is ka pakka jawab nahi mila. Yeh kis tax, "
    "section ya transaction ke baare mein hai?",
}


def clarifying_question(
    reason: RefusalReason, language: Language, year: TaxYear, *, suggested: str | None = None
) -> str:
    """The question to ask back, in the user's language.

    The model's own suggestion is unchecked text, so it is used only when it is short, really a
    question, and states no figures. Otherwise a fixed question is asked.
    """
    if suggested and _is_harmless(suggested):
        return suggested.strip()
    texts = _NO_LAW if reason is RefusalReason.NO_LAW_FOR_YEAR else _NO_EVIDENCE
    return texts[language].format(year=year)


def _is_harmless(suggestion: str) -> bool:
    text = suggestion.strip()
    return (
        len(text) <= _MAX_SUGGESTION
        and text.endswith(("?", "؟"))
        and not any(c.isdigit() for c in text)
        and "://" not in text
    )
