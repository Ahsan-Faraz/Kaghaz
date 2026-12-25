"""What Langfuse receives."""

import json
import uuid

import pytest
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from pydantic import SecretStr, ValidationError

from kaghaz.core.config import Settings, get_settings
from kaghaz.core.trace import record, step
from kaghaz.observability.tracing import LangfuseSink, create_sink
from kaghaz.privacy.pii import mask_identifiers

pytestmark = pytest.mark.unit
CNIC = "00000-0000000-0"


def _sink() -> tuple[LangfuseSink, InMemorySpanExporter]:
    memory = InMemorySpanExporter()
    sink = LangfuseSink(
        "http://langfuse.test",
        public_key=f"pk-lf-{uuid.uuid4()}",  # the library keeps one client per key
        secret_key="sk-lf-test",
        environment="test",
        mask=mask_identifiers,
        exporter=memory,
    )
    return sink, memory


def _sent(sink: LangfuseSink, memory: InMemorySpanExporter) -> dict[str, ReadableSpan]:
    sink.close()
    return {span.name: span for span in memory.get_finished_spans()}


def test_the_record_keeps_its_id_order_times_and_model_usage() -> None:
    sink, memory = _sink()
    trace_id = uuid.uuid7()

    with (
        record("question", trace_id, sink=sink) as whole,
        step("write"),
        step("answer.v3", kind="model", model="ollama/m") as call,
    ):
        call.keep(input="ask", output="reply")
        call.note(input_size=10, output_size=2, cost_usd=0.0, read_seconds=1.5)

    spans = _sent(sink, memory)
    root, write, model = spans["question"], spans["write"], spans["answer.v3"]
    assert {s.context.trace_id for s in spans.values()} == {trace_id.int}
    assert write.parent
    assert write.parent.span_id == root.context.span_id
    assert model.parent
    assert model.parent.span_id == write.context.span_id
    assert root.start_time <= write.start_time <= model.start_time
    assert root.end_time - root.start_time == int(whole.seconds * 1_000_000_000)
    found = dict(model.attributes or {})
    assert found["langfuse.observation.type"] == "generation"
    assert found["langfuse.observation.model.name"] == "ollama/m"
    assert json.loads(found["langfuse.observation.usage_details"]) == {"input": 10, "output": 2}
    assert json.loads(found["langfuse.observation.cost_details"]) == {"total": 0.0}
    assert found["langfuse.observation.metadata.read_seconds"] == "1.5"


def test_an_identifier_that_a_caller_forgot_to_mask_is_masked_before_sending() -> None:
    sink, memory = _sink()

    with record("question", uuid.uuid7(), sink=sink) as root:
        root.keep(input=f"my CNIC is {CNIC}", output=f"yours is {CNIC}")

    sent = str(dict(_sent(sink, memory)["question"].attributes or {}))
    assert CNIC not in sent
    assert "my CNIC is" in sent


def test_a_broken_tracer_never_breaks_the_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    sink, _ = _sink()

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("tracer is broken")

    monkeypatch.setattr(sink, "_send", fail)
    with record("question", uuid.uuid7(), sink=sink):
        answer = "still here"
    assert answer == "still here"


def _settings(**changes: object) -> Settings:
    return Settings.model_validate(get_settings().model_dump() | changes)


def test_tracing_is_off_unless_an_address_is_given(monkeypatch: pytest.MonkeyPatch) -> None:
    # The library alone would read these and send everything to its own cloud.
    monkeypatch.setenv("LANGFUSE_PUBLIC_KEY", "pk-lf-x")
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "sk-lf-x")
    nothing = {"langfuse_base_url": "", "langfuse_public_key": "", "langfuse_secret_key": ""}
    assert create_sink(_settings(**nothing), mask=mask_identifiers) is None


def test_half_a_configuration_is_refused() -> None:
    with pytest.raises(ValidationError, match="KAGHAZ_LANGFUSE_BASE_URL"):
        _settings(langfuse_public_key="pk-lf-x", langfuse_secret_key=SecretStr("sk-lf-x"))
