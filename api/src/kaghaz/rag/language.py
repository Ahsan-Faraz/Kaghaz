"""Language detection (English, Urdu, Roman Urdu).

Roman Urdu normalisation and query rewriting come with milestone 7.
"""

import re
from typing import Literal

Language = Literal["en", "ur", "roman_ur"]

_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06ff]")
_LATIN = re.compile(r"[a-z]", re.IGNORECASE)
# Common Roman Urdu words that are not also English words.
_ROMAN_URDU = frozenset(
    re.findall(
        r"[a-z]+",
        """
        kya kia hai hain hy tha thi thay ka ki ke mein mai mujhe meri mera mere ko se par pe kitna
        kitni kitne kitnay kab kaise kaisay kaun kon kahan nahi nahin nai aur ya agar tou toh karna
        karne karni karein kare hota hoti hotay gaya gayi liye lia wala wali walay saal raqam dena
        deni lagta lagega lagay jata jati kyun kyu apna apni becha bechne khareeda khareedne zaroori
        din sakta sakti sakte hoga hogi raha rahi pichle
        """,
    )
)
_MIN_ROMAN_WORDS = 2


def detect_language(text: str) -> Language:
    """Language of a question, by script and then by common Roman Urdu words."""
    if len(_ARABIC_SCRIPT.findall(text)) > len(_LATIN.findall(text)):
        return "ur"
    words = re.findall(r"[a-z]+", text.lower())
    return "roman_ur" if sum(w in _ROMAN_URDU for w in words) >= _MIN_ROMAN_WORDS else "en"
