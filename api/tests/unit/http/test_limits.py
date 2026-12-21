import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from kaghaz.http.limits import BodySizeLimitMiddleware

pytestmark = [pytest.mark.unit, pytest.mark.security]


async def _echo(request: Request) -> PlainTextResponse:
    return PlainTextResponse(str(len(await request.body())))


def _client() -> TestClient:
    app = Starlette(routes=[Route("/", _echo, methods=["POST"])])
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=100)
    return TestClient(app)


def test_small_body_passes() -> None:
    assert _client().post("/", content=b"x" * 100).text == "100"


def test_declared_oversize_is_rejected() -> None:
    assert _client().post("/", content=b"x" * 101).status_code == 413


def test_chunked_oversize_without_length_is_rejected() -> None:
    def chunks():
        yield b"x" * 60
        yield b"x" * 60

    assert _client().post("/", content=chunks()).status_code == 413
