"""What everyday Urdu words mean in tax law, for the model that translates questions.

A small model leaves such words untranslated ("khilari") or drops them ("neelami"), and then the
search looks for the wrong rule.
"""

import re

# Each line: the spellings, then the words the law uses.
_MEANINGS = """
    khilari khiladi khilariyon کھلاڑی کھلاڑیوں = sportsperson
    khaad khad کھاد = fertilizer
    neelami nilami neelam نیلامی نیلام = sale by auction
    load لوڈ = prepaid mobile phone card or top-up
    munafa منافع منافعے = profit (from a bank account: profit on debt)
    tankhwah تنخواہ = salary
    kharcha اخراجات خرچہ = expenditure, deduction
    bijli بجلی = electricity
    gari gaari گاڑی گاڑیوں = motor vehicle
    tohfa تحفہ = gift
    wirasat virasat وراثت = inheritance
    zewar zewarat زیور زیورات = jewellery
    zaraat zarai زرعی زراعت = agricultural
    ghalti غلطی = by mistake or error
    mangna mangwana مانگنا = to claim
    muddat مدت = time limit
    jurmana جرمانہ = penalty
    dukandar دکاندار = retailer
"""
_BY_WORD = {
    word: meaning.strip()
    for line in _MEANINGS.strip().splitlines()
    for words, _, meaning in (line.partition("="),)
    for word in words.split()
}
_WORD = re.compile(r"\w+")


def meanings_in(question: str) -> dict[str, str]:
    """The listed words that occur in a question, in order, with their meaning in tax law."""
    words = dict.fromkeys(_WORD.findall(question.casefold()))
    return {word: _BY_WORD[word] for word in words if word in _BY_WORD}
