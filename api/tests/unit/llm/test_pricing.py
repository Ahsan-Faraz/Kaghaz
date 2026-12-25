from decimal import Decimal

import pytest

from kaghaz.llm.pricing import api_equivalent_usd


@pytest.mark.unit
def test_input_and_output_have_their_own_price() -> None:
    assert api_equivalent_usd(1_000_000, 0) == Decimal("0.10")
    assert api_equivalent_usd(0, 1_000_000) == Decimal("0.50")
    assert api_equivalent_usd(3000, 100) == Decimal("0.00035")
