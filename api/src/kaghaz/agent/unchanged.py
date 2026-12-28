"""Say that a section did not change, in the user's language, without asking a model.

Code compares the two editions, so there is nothing left to judge. The small model often turned
"the text is the same" into a refusal, because it looked for a change that does not exist.
"""

from typing import TypedDict

from kaghaz.rag.language import Language


class Unchanged(TypedDict):
    """A section whose text is the same in two editions. JSON values: it is part of the state."""

    chunk_id: str  # the comparison that shows it, to cite it
    section: str
    law: str
    years: list[int]


# Rates are often in a Schedule, which is not compared: "the same" must not sound like more.
_SAME: dict[Language, str] = {
    "en": "The text of section {section} of the {law} is the same in tax years {a} and {b}. "
    "Rates in the Schedules are separate and were not compared.",
    "ur": "{law} کے سیکشن {section} کا متن ٹیکس سال {a} اور {b} میں ایک ہی ہے، "
    "کوئی تبدیلی نہیں ہوئی۔ شیڈول میں دی گئی شرحیں الگ ہیں اور ان کا موازنہ نہیں کیا گیا۔",  # noqa: RUF001
    "roman_ur": "{law} ke section {section} ka matan tax year {a} aur {b} mein same hai, koi "
    "tabdeeli nahi hui. Schedules mein di gayi rates alag hain aur un ka muqabla nahi kiya gaya.",
}


def say_unchanged(found: Unchanged, language: Language) -> str:
    """The sentence for the answer."""
    first, second = found["years"]
    return _SAME[language].format(section=found["section"], law=found["law"], a=first, b=second)
