"""What is hidden on the pages of a published judgment (made-up people)."""

import pytest

from kaghaz.privacy.judgments import spans_to_hide

pytestmark = pytest.mark.unit


def visible(*lines: str) -> list[str]:
    """The lines with hidden characters shown as #."""
    out = []
    for line, spans in zip(lines, spans_to_hide(lines), strict=True):
        chars = list(line)
        for start, end in spans:
            chars[start:end] = "#" * (end - start)
        out.append("".join(chars))
    return out


def test_a_home_address_is_hidden_and_the_party_stays() -> None:
    shown = visible(
        "Sample Person s/o Another Person",
        "r/o House No. 0, Sample Street,",
        "Sample Town, Karachi",
        "bearing CNIC no.00000-0000000-0",
        "Versus",
        "Federation of Pakistan",
    )

    assert shown[0] == "Sample Person s/o Another Person"
    assert shown[1].startswith("r/o ###")
    assert "Town" not in shown[2]
    assert "0000" not in shown[3]
    assert shown[4:] == ["Versus", "Federation of Pakistan"]


def test_resident_of_hides_an_address_only_after_a_persons_parentage() -> None:
    person = visible("Sample Person son of Another Person,", "resident of 00-D, Sample Road")
    treaty = "income derived by a resident of a Contracting State may be taxed"

    assert person[1] == "resident of " + "#" * len("00-D, Sample Road")
    assert visible(treaty) == [treaty]


def test_the_partys_role_after_an_address_stays() -> None:
    shown = visible("R/o Sample Colony Quetta. ....Petitioner", "VERSUS")

    assert "Colony" not in shown[0]
    assert shown[0].endswith("....Petitioner")


def test_a_garbled_identity_number_is_hidden() -> None:
    assert "9" not in visible("bearing CNIC n0.4230] -999°999-9")[0]


@pytest.mark.parametrize(
    "line",
    [
        "a resident individual shall pay tax under section 7E",
        "Heard. 2. Section 122(5A) of the Income Tax Ordinance, 2001",
        "Writ Petition No.0000000 of 2021 was dismissed on 21.06.2021.",
    ],
)
def test_the_courts_words_are_untouched(line: str) -> None:
    assert visible(line) == [line]
