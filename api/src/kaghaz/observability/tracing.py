"""Sends finished recordings to a Langfuse server.

There is no default address on purpose: the Langfuse library falls back to its own cloud, and a
privacy-first app must never send anything there because a setting was forgotten.
"""

import json
from collections.abc import Callable

import structlog
from langfuse import Langfuse
from opentelemetry.context import Context
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SpanExporter
from opentelemetry.sdk.trace.id_generator import RandomIdGenerator
from opentelemetry.trace import (
    NonRecordingSpan,
    SpanContext,
    Status,
    StatusCode,
    TraceFlags,
    set_span_in_context,
)

from kaghaz.core.config import Settings
from kaghaz.core.trace import Recording, Step

log = structlog.get_logger(__name__)
_SECOND = 1_000_000_000
_OBSERVATION = "langfuse.observation"


class LangfuseSink:
    """Turns a recording into Langfuse observations. Sending happens on a background thread."""

    def __init__(
        self,
        base_url: str,
        *,
        public_key: str,
        secret_key: str,
        environment: str,
        mask: Callable[[str], str],
        exporter: SpanExporter | None = None,
    ) -> None:
        """Connect lazily.

        Args:
            base_url: Address of the Langfuse server.
            public_key: Project key.
            secret_key: Project secret.
            environment: Shown in Langfuse, e.g. ``local``.
            mask: Applied to every text once more, in case a caller forgot.
            exporter: Replaces the network in tests.
        """
        provider = TracerProvider()
        self._client = Langfuse(
            base_url=base_url,
            public_key=public_key,
            secret_key=secret_key,
            environment=environment,
            tracer_provider=provider,
            should_export_span=lambda _: True,
            span_exporter=exporter,
        )
        self._tracer = provider.get_tracer("kaghaz")
        self._mask = mask

    def __call__(self, recording: Recording) -> None:
        """Queue a recording. A broken tracer must never cost the user their answer."""
        try:
            self._send(recording, _root_context(recording), root=True)
        except Exception as error:  # noqa: BLE001  # reason: see docstring
            log.warning("trace_not_sent", error_type=type(error).__name__)

    def close(self) -> None:
        """Send what is still queued; blocking."""
        self._client.shutdown()

    def _send(self, step: Step, context: Context, *, root: bool = False) -> None:
        span = self._tracer.start_span(
            step.name,
            context=context,
            start_time=step.started_ns,
            attributes=self._attributes(step, root=root),
        )
        if step.error:
            span.set_status(Status(StatusCode.ERROR, step.error))
        inside = set_span_in_context(span, context)
        for inner in step.steps:
            self._send(inner, inside)
        span.end(step.started_ns + int(step.seconds * _SECOND))

    def _attributes(self, step: Step, *, root: bool) -> dict[str, str | bool]:
        facts = dict(step.facts)
        found: dict[str, str | bool] = {}
        if step.kind == "model":
            found[f"{_OBSERVATION}.type"] = "generation"
            found[f"{_OBSERVATION}.model.name"] = str(facts.pop("model", "unknown"))
            usage = {"input": facts.pop("input_size", 0), "output": facts.pop("output_size", 0)}
            found[f"{_OBSERVATION}.usage_details"] = json.dumps(usage)
            found[f"{_OBSERVATION}.cost_details"] = json.dumps(
                {"total": facts.pop("cost_usd", 0.0)}
            )
        else:
            found[f"{_OBSERVATION}.type"] = "span"
        if step.input is not None:
            found[f"{_OBSERVATION}.input"] = self._mask(step.input)
        if step.output is not None:
            found[f"{_OBSERVATION}.output"] = self._mask(step.output)
        if step.error:
            found[f"{_OBSERVATION}.level"] = "ERROR"
            found[f"{_OBSERVATION}.status_message"] = step.error
        for name, fact in facts.items():
            found[f"{_OBSERVATION}.metadata.{name}"] = json.dumps(fact)
        if root:
            found["langfuse.internal.as_root"] = True
            found["langfuse.trace.name"] = step.name
        return found


def create_sink(settings: Settings, *, mask: Callable[[str], str]) -> LangfuseSink | None:
    """The Langfuse server named in the settings, or ``None`` if tracing is off."""
    url, public = settings.langfuse_base_url, settings.langfuse_public_key
    secret = settings.langfuse_secret_key
    if not (url and public and secret):
        return None
    return LangfuseSink(
        url,
        public_key=public,
        secret_key=secret.get_secret_value(),
        environment=settings.environment,
        mask=mask,
    )


def _root_context(recording: Recording) -> Context:
    """Makes the trace id ours, so an answer and its record share one id."""
    parent = SpanContext(
        trace_id=recording.trace_id.int,
        span_id=RandomIdGenerator().generate_span_id(),
        is_remote=True,
        trace_flags=TraceFlags(TraceFlags.SAMPLED),
    )
    return set_span_in_context(NonRecordingSpan(parent), Context())
