"""What the same tokens would have cost at a hosted model.

Local models cost nothing per answer. The estimate says what a move to an API would cost. Another
model counts tokens a little differently, so this is a rough figure and never a bill.
"""

from decimal import Decimal

# Claude Haiku 5.5, USD per million tokens for prompts up to 100,000 tokens, read on 2026-12-26:
# https://platform.claude.com/docs/en/models/haiku-5-5/overview
COMPARED_WITH = "claude-haiku-5-5"
_INPUT, _OUTPUT = Decimal("0.10"), Decimal("0.50")
_MILLION = 1_000_000


def api_equivalent_usd(tokens_in: int, tokens_out: int) -> Decimal:
    """Estimated price of a call at ``COMPARED_WITH``, without caching or batch discounts."""
    return (tokens_in * _INPUT + tokens_out * _OUTPUT) / _MILLION
