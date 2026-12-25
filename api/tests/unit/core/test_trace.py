"""Recording the steps of a request."""

import asyncio
import uuid

import pytest

from kaghaz.core.trace import Recording, record, step

pytestmark = pytest.mark.unit


async def test_steps_nest_and_repeated_ones_are_added_up() -> None:
    kept: list[Recording] = []
    trace_id = uuid.uuid7()

    with record("question", trace_id, sink=kept.append):
        with step("search", tax_year=2026) as search:
            await asyncio.to_thread(_inner)
            search.note(found=3)
        with step("write"), step("model", kind="model"):
            pass
        with step("write"):
            pass

    (root,) = kept
    assert root.trace_id == trace_id
    assert [s.name for s in root.steps] == ["search", "write", "write"]
    assert root.steps[0].facts == {"tax_year": 2026, "found": 3}
    assert [s.name for s in root.steps[0].steps] == ["inner"]  # also from another thread
    assert list(root.timings()) == ["search", "write"]
    assert root.seconds >= sum(s.seconds for s in root.steps)


def _inner() -> None:
    with step("inner"):
        pass


def test_an_error_is_recorded_by_type_only_and_still_raised() -> None:
    kept: list[Recording] = []

    with (
        pytest.raises(ValueError, match="private"),
        record("question", uuid.uuid7(), sink=kept.append),
        step("write"),
    ):
        raise ValueError("private words")

    assert (kept[0].error, kept[0].steps[0].error) == ("ValueError", "ValueError")
    assert "private" not in repr(kept[0])


def test_private_documents_leave_no_text_at_any_depth() -> None:
    kept: list[Recording] = []

    with (
        record("notice", uuid.uuid7(), sink=kept.append, keeps_text=False) as root,
        step("read"),
        step("model", kind="model") as call,
    ):
        root.keep(input="letter")
        call.keep(input="letter", output="fields")
        call.note(input_size=7)

    assert "letter" not in repr(kept[0])
    assert "fields" not in repr(kept[0])
    assert kept[0].steps[0].steps[0].facts == {"input_size": 7}


def test_a_step_outside_a_recording_keeps_nothing() -> None:
    with step("search") as alone:
        alone.keep(input="text")
    assert alone.input is None


async def test_requests_at_the_same_time_do_not_mix() -> None:
    kept: list[Recording] = []

    async def one(name: str) -> None:
        with record(name, uuid.uuid7(), sink=kept.append), step(f"{name}-step"):
            await asyncio.sleep(0.01)

    await asyncio.gather(one("a"), one("b"))

    assert {r.name: [s.name for s in r.steps] for r in kept} == {"a": ["a-step"], "b": ["b-step"]}
