import pytest

from kaghaz.ml.name_finder import windows

pytestmark = pytest.mark.unit


def test_a_short_text_is_one_piece() -> None:
    assert windows("one\ntwo") == [(0, "one\ntwo")]
    assert windows("") == []


@pytest.mark.parametrize("size", [10, 12, 25])
def test_pieces_cover_the_text_and_keep_their_positions(size: int) -> None:
    text = "aaaa bbbb\ncccc\ndddd eeee ffff gggg hhhh\niiii\njjjj"
    pieces = windows(text, size)

    assert all(text[start : start + len(piece)] == piece for start, piece in pieces)
    assert all(len(piece) <= size for _, piece in pieces)
    covered = {n for start, piece in pieces for n in range(start, start + len(piece))}
    assert covered == set(range(len(text)))


def test_a_name_across_two_lines_is_whole_in_one_piece() -> None:
    text = "xxxxxxxx\nto Testa\nPersonova\nyyyyyyyy\n"

    assert any("Testa\nPersonova" in piece for _, piece in windows(text, 20))
