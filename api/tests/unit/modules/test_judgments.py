import pytest

from kaghaz.core.errors import ValidationFailedError
from kaghaz.modules.judgments.service import base_section

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("typed", "number"),
    [
        ("122(9)", "122"),
        ("u/s 122", "122"),
        ("7e", "7E"),
        ("236-K", "236K"),
        ("214(C)", "214C"),
        ("section 177(1)", "177"),
        ("  ", None),
        (None, None),
    ],
)
def test_a_typed_section_becomes_its_base_number(typed: str | None, number: str | None) -> None:
    assert base_section(typed) == number


def test_text_without_a_number_is_refused() -> None:
    with pytest.raises(ValidationFailedError):
        base_section("audit")
