"""Everyday Urdu words and what they mean in tax law."""

import pytest

from kaghaz.rag.glossary import meanings_in

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("question", "words"),
    [
        ("Khaad ke dealer ko kitna tax?", ["khaad"]),
        ("کھلاڑی کو تنخواہ پر ٹیکس؟", ["کھلاڑی", "تنخواہ"]),
        ("khaadi ka kapra", []),  # a longer word that only starts the same
        ("levy kitni hai?", []),
    ],
)
def test_listed_words_are_found_whole_and_in_order(question: str, words: list[str]) -> None:
    assert list(meanings_in(question)) == words


def test_spellings_of_one_word_share_a_meaning() -> None:
    meanings = meanings_in("khilari khiladi کھلاڑی")

    assert set(meanings.values()) == {"sportsperson"}
