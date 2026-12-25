"""A record of what happened while one request was handled: steps, how long each took, and why.

It lives in the lowest layer so that search, reranking and the language model can all report to it
without knowing each other or where the record goes. Outside a recording, a step costs nothing and
is thrown away.
"""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

import structlog

log = structlog.get_logger(__name__)
type Fact = str | int | float | bool | list[str] | None


@dataclass(slots=True)
class Step:
    """One step and the steps inside it.

    ``facts`` are ids, counts and scores, never text from a user or a document. Text goes through
    ``keep``, which drops it when the recording must not hold any.
    """

    name: str
    kind: Literal["step", "model"] = "step"
    keeps_text: bool = True
    started_ns: int = field(default_factory=time.time_ns)
    seconds: float = 0.0
    facts: dict[str, Fact] = field(default_factory=dict)
    input: str | None = None
    output: str | None = None
    error: str | None = None  # the type only: messages can quote what was sent
    steps: list[Step] = field(default_factory=list)

    def note(self, **facts: Fact) -> None:
        """Add ids, counts or scores."""
        self.facts.update(facts)

    def keep(self, *, input: str | None = None, output: str | None = None) -> None:  # noqa: A002
        """Add text whose identifiers are already masked."""
        if self.keeps_text:
            self.input = self.input if input is None else input
            self.output = self.output if output is None else output

    def timings(self) -> dict[str, float]:
        """Seconds per kind of step directly inside this one; a repeated step is added up."""
        totals: dict[str, float] = {}
        for inner in self.steps:
            totals[inner.name] = totals.get(inner.name, 0.0) + inner.seconds
        return {name: round(seconds, 2) for name, seconds in totals.items()}


@dataclass(slots=True, kw_only=True)
class Recording(Step):
    """A whole request."""

    trace_id: UUID


type Sink = Callable[[Recording], None]
_current: ContextVar[Step | None] = ContextVar("current_step", default=None)


@contextmanager
def record(
    name: str, trace_id: UUID, *, sink: Sink | None = None, keeps_text: bool = True
) -> Iterator[Recording]:
    """Record the steps of one request; the timings go to the log, everything to the sink.

    Args:
        name: What kind of request this is.
        trace_id: Id to find the record by.
        sink: Where the finished record goes. It must not raise.
        keeps_text: False for private documents: then only ids, counts and times are recorded.
    """
    recording = Recording(name=name, keeps_text=keeps_text, trace_id=trace_id)
    try:
        with _timed(recording):
            yield recording
    finally:
        log.info(
            "request_timed",
            kind=name,
            trace_id=str(trace_id),
            seconds=round(recording.seconds, 2),
            error=recording.error,
            steps=recording.timings(),
        )
        if sink:
            sink(recording)


@contextmanager
def step(name: str, *, kind: Literal["step", "model"] = "step", **facts: Fact) -> Iterator[Step]:
    """Time a step of the request being recorded, if there is one."""
    parent = _current.get()
    inner = Step(name, kind, keeps_text=parent is not None and parent.keeps_text, facts=facts)
    if parent is not None:
        parent.steps.append(inner)
    with _timed(inner):
        yield inner


@contextmanager
def _timed(current: Step) -> Iterator[None]:
    token, started = _current.set(current), time.perf_counter()
    try:
        yield
    except BaseException as error:  # also when the user leaves and the request is cancelled
        current.error = type(error).__name__
        raise
    finally:
        current.seconds = time.perf_counter() - started
        _current.reset(token)
