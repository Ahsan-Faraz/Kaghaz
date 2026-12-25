import pytest

from kaghaz.privacy.pii import mask_identifiers

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("My CNIC is 00000-0000000-0, help", "My CNIC is [CNIC_1], help"),
        ("CNIC 0000000000000", "CNIC [CNIC_1]"),
        ("CNIC " + "\u06f0" * 5 + "-" + "\u06f0" * 7 + "-\u06f0", "CNIC [CNIC_1]"),
        ("call 0300-0000000 or +92 300 0000000", "call [PHONE_1] or [PHONE_2]"),
        ("write to someone@example.com.", "write to [EMAIL_1]."),
        ("IBAN PK00TEST0000000000000000", "IBAN [IBAN_1]"),
        ("IBAN PK00 TEST 0000 0000 0000 0000", "IBAN [IBAN_1]"),
        ("STRN 00-00-0000-000-00", "STRN [STRN_1]"),
        ("NTN 0000000-0", "NTN [NTN_1]"),
        ("call 042-00000000 today".replace("042-0", "042-9"), "call [PHONE_1] today"),
        ("my account number is 000000000000", "my account number is [ACCOUNT_1]"),
        ("bank account 0000-0000000", "bank account [ACCOUNT_1]"),
        ("passport AA0000000", "passport [PASSPORT_1]"),
        ("NTN.0000000-0", "NTN.[NTN_1]"),
        ("NTN No. 0000000 - 0", "NTN No. [NTN_1]"),
        ("write to some.one @ example. com. pk today", "write to [EMAIL_1] today"),
        ("mera NTN number 0000000 hai", "mera NTN number [NTN_1] hai"),
    ],
)
def test_identifiers_are_masked(text: str, expected: str) -> None:
    assert mask_identifiers(text) == expected


def test_the_same_value_keeps_its_placeholder() -> None:
    text = "00000-0000000-0 and 11111-1111111-1, again 00000-0000000-0"

    assert mask_identifiers(text) == "[CNIC_1] and [CNIC_2], again [CNIC_1]"


@pytest.mark.parametrize(
    "text",
    [
        "tax on Rs. 50,000,000 in 2025-26 under section 236K",
        "SRO 1330(I)/2017 dated 30.12.2017",
        "income of 1200000 rupees, rate 1.25%",
        "tax on account of 1200000 rupees",
        "further tax @ 3. Common stock and 50 @ 17.5",
        "S.R.O. 586(I)/91 and form IT-2 for 2025-2026",
    ],
)
def test_amounts_years_and_law_numbers_are_kept(text: str) -> None:
    assert mask_identifiers(text) == text
