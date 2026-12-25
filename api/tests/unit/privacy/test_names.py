import pytest
from cryptography.fernet import Fernet

from kaghaz.core.errors import KaghazError
from kaghaz.core.types import NamedSpan
from kaghaz.privacy.crypto import PiiCipher
from kaghaz.privacy.pii import mask_document, unmask

pytestmark = [pytest.mark.unit, pytest.mark.security]


class FakeModel:
    """Reports the given words wherever they stand."""

    def __init__(self, *found: tuple[str, str, float]) -> None:
        self.found = found

    def find(self, text: str) -> list[NamedSpan]:
        return [
            NamedSpan(label, text.index(word), text.index(word) + len(word), score)
            for label, word, score in self.found
            if word in text
        ]


def test_the_model_finds_names_without_a_label() -> None:
    model = FakeModel(("PER", "Testa Personova", 0.9), ("LOC", "Sample Town", 0.9))
    text = "Bought from Testa Personova of Sample Town.\nPersonova was paid."

    assert mask_document(text).text == text
    masked = mask_document(text, model)
    assert masked.text == "Bought from [NAME_1] of [ADDRESS_1].\n[NAME_1] was paid."


def test_a_name_the_model_cuts_short_is_completed() -> None:
    masked = mask_document("Invoices of Sample Moon Fabrics.", FakeModel(("ORG", "Sample", 0.6)))

    assert masked.text == "Invoices of [NAME_1]."


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Regional Tax Office, Lahore", ("ORG", "Regional Tax Office", 1.0)),
        ("the city of Karachi", ("LOC", "Karachi", 1.0)),
        ("a Penalty applies", ("PER", "Penalty", 1.0)),
        ("the Sampleword applies", ("PER", "Sampleword", 0.6)),
    ],
)
def test_the_letters_own_words_and_weak_guesses_are_kept(
    text: str, found: tuple[str, str, float]
) -> None:
    assert mask_document(text, FakeModel(found)).text == text


def test_the_model_cannot_break_a_placeholder() -> None:
    masked = mask_document("Mr. Testa Personova came.", FakeModel(("ORG", "NAME", 1.0)))

    assert masked.text == "Mr. [NAME_1] came."


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Name: Test Person", "Name: [NAME_1]"),
        ("Taxpayer: TEST PERSON S/O OLD PERSON", "Taxpayer: [NAME_1] S/O [NAME_2]"),
        ("Mr. Test Person may attend.", "Mr. [NAME_1] may attend."),
        ("Mr./Ms. Test Person,", "Mr./Ms. [NAME_1],"),
        ("M/s Test Star Traders owes tax", "M/s [NAME_1] owes tax"),
        ("(Test Person)\nDeputy Commissioner Inland Revenue",
         "([NAME_1])\nDeputy Commissioner Inland Revenue"),
        ("Address: House 1, Test Road, Lahore", "Address: [ADDRESS_1]"),
        ("Name  Test Person  Address  House 1, Test Road",
         "Name  [NAME_1]  Address  [ADDRESS_1]"),
        ("نام: محمد ٹیسٹ ولد احمد ٹیسٹ", "نام: [NAME_1] ولد [NAME_2]"),
    ],
)  # fmt: skip
def test_names_and_addresses_are_masked(text: str, expected: str) -> None:
    assert mask_document(text).text == expected


def test_a_name_found_once_is_masked_everywhere() -> None:
    masked = mask_document("Ms. Testa Personova\nDear Personova,\nTESTA must reply.").text

    assert masked == "Ms. [NAME_1]\nDear [NAME_1],\n[NAME_1] must reply."


@pytest.mark.parametrize(
    "text",
    [
        "To\nThe Chief Commissioner Inland Revenue\nRegional Tax Office, Lahore\nSubject: Return",
        "Wealth Statement\nInspector Inland Revenue",
        "Tax Year 2024 under section 122(9) of the Income Tax Ordinance, 2001",
        "Pay Rs. 1,200,000 on or before 12-01-2026",
        "Office of the Commissioner, Unit 4",
    ],
)
def test_the_words_of_the_notice_itself_are_kept(text: str) -> None:
    assert mask_document(text).text == text


def test_unmask_restores_the_original_text() -> None:
    text = "Name: Test Person\nNTN: 0000000-0\nAddress: House 1, Sample Road\nCell: 0300-0000000"
    masked = mask_document(text)

    assert "Test" not in masked.text
    assert "Sample" not in masked.text
    assert "0000" not in masked.text
    assert unmask(masked.text, masked.values) == text


def test_unmask_leaves_unknown_placeholders() -> None:
    assert unmask("[NAME_9] and [note]", {"[NAME_1]": "x"}) == "[NAME_9] and [note]"


def test_a_value_is_encrypted_and_read_back_after_key_rotation() -> None:
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    token = PiiCipher(old).encrypt("Test Person")

    assert b"Test" not in token
    assert PiiCipher(f"{new},{old}").decrypt(token) == "Test Person"
    with pytest.raises(KaghazError):
        PiiCipher(new).decrypt(token)


def test_a_missing_key_is_refused() -> None:
    with pytest.raises(ValueError, match="no PII encryption key"):
        PiiCipher(" , ")
