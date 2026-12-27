"""Making a key from the command line."""

import httpx
import pytest

from kaghaz_mcp.new_key import desktop_settings, make_key

pytestmark = pytest.mark.unit


def _http(login: int, made: int) -> httpx.Client:
    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            return httpx.Response(login, json={"access_token": "t"})
        assert request.headers["authorization"] == "Bearer t"
        return httpx.Response(made, json={"key": "kaghaz_x"})

    return httpx.Client(base_url="http://test/api/v1", transport=httpx.MockTransport(answer))


def test_key_is_made_after_signing_in() -> None:
    assert make_key(_http(200, 201), "a@example.com", "pw", reads_notices=False) == "kaghaz_x"


@pytest.mark.parametrize(
    ("login", "made", "said"), [(401, 201, "email and password"), (200, 403, "Only an admin")]
)
def test_refusal_is_explained(login: int, made: int, said: str) -> None:
    with pytest.raises(SystemExit, match=said):
        make_key(_http(login, made), "a@example.com", "pw", reads_notices=False)


def test_settings_hold_the_command_and_the_key() -> None:
    entry = desktop_settings("kaghaz_x")["mcpServers"]["kaghaz"]

    assert entry["env"] == {"KAGHAZ_MCP_API_KEY": "kaghaz_x"}
    assert entry["command"]
