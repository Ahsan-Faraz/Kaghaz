"""Language detection (English, Urdu, Roman Urdu) and one spelling for Roman Urdu words."""

import re
from typing import Literal

Language = Literal["en", "ur", "roman_ur"]

_ARABIC_SCRIPT = re.compile(r"[\u0600-\u06ff]")
_LATIN = re.compile(r"[a-z]", re.IGNORECASE)
_WORD = re.compile(r"[a-z]+", re.IGNORECASE)

# Roman Urdu has no fixed spelling: the first word of each line stands for the others.
_SPELLINGS = """
    kya kia keya
    hai hy hay he hae
    hain hen hein
    mein mai mei main
    nahi nahin nai nhi nahe
    tha thaa
    thay thae
    ko koo
    par pe pay
    kitna kitnaa ktna
    kitne kitnay ktne
    kitni ktni
    kaise kaisay kese kesay
    kaun kon
    kahan kahaan kidhar
    kyun kyu kiun kyon
    saal sal
    saalon salon saalo
    baad bad
    andar ander
    zyada ziada zyadah ziyada
    karna krna
    karne karnay krne krnay
    karni krni
    karwana karwane karwanay krwana
    hota hotaa
    hote hotay
    lagta lgta
    lagega lagayga lagega
    jama jamma
    raqam rakam
    liye liay lye
    wala walla
    wale walay
    gaya gya
    khilaf khilaaf
    tankhwah tankhwa tankhuwah tankhah
    jurmana jurmaana
    munafa munafay munafe manafa
    nuqsan nuksan nuqsaan
    khareedna khareedne khareedna kharidna kharidne khareednay
    bechna bechne bechnay baichna baichne
    zameen zamin
    karobar karobaar kaarobar
    mulazim mulazm mulaazim
"""
# Spellings that are English words too: they are changed only once a text is known to be
# Roman Urdu, and never help to decide that it is.
_ALSO_ENGLISH = frozenset({"he", "hay", "hen", "main", "pay", "pe", "bad", "par", "salon", "sal"})
_CANONICAL = {
    variant: line.split()[0] for line in _SPELLINGS.strip().splitlines() for variant in line.split()
}
# Other common Roman Urdu words that are not also English words.
_OTHER_WORDS = """
    thi ka ki ke mujhe meri mera mere se kab aur ya agar tou toh karein kare hoti gayi lia wali
    dena deni lagay jata jati jate jaye apna apni becha khareeda zaroori din sakta sakti sakte
    hoga hogi raha rahi pichle aglay agle tak kat katta katay kata aye aaye nikal kisi kis jo
    bande banda ghar gari qanoon tareekh aakhri kharcha kamai darkhast faisla faislay muddat
"""
_ROMAN_URDU = frozenset({*_WORD.findall(_OTHER_WORDS), *_CANONICAL}) - _ALSO_ENGLISH
# One of these is proof enough: no English question contains them.
_DECISIVE = frozenset({"kya", "kia", "kitna", "kitni", "kitne", "kitnay", "hai", "hain", "nahi"})
_MIN_ROMAN_WORDS = 2


def detect_language(text: str) -> Language:
    """Language of a question, by script and then by common Roman Urdu words."""
    if len(_ARABIC_SCRIPT.findall(text)) > len(_LATIN.findall(text)):
        return "ur"
    words = [word.lower() for word in _WORD.findall(text)]
    common = sum(word in _ROMAN_URDU for word in words)
    return "roman_ur" if common >= _MIN_ROMAN_WORDS or _DECISIVE & set(words) else "en"


def normalise_roman_urdu(text: str) -> str:
    """Give common Roman Urdu words one spelling ("kitnay", "ktne" become "kitne").

    Only for text already detected as Roman Urdu. Unknown words, English terms, numbers and
    section references stay exactly as written.
    """
    return _WORD.sub(lambda match: _CANONICAL.get(match[0].lower(), match[0]), text)
