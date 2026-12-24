import hashlib
from pathlib import Path

import httpx
import pytest

from kaghaz_worker.bundle import PackageError, download

pytestmark = pytest.mark.unit
DATA = b"law " * 1000
SHA = hashlib.sha256(DATA).hexdigest()


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


def test_download_carries_on_after_a_lost_connection(tmp_path: Path) -> None:
    ranges: list[str | None] = []

    def serve(request: httpx.Request) -> httpx.Response:
        ranges.append(request.headers.get("Range"))
        if len(ranges) == 1:
            raise httpx.ConnectError("no network")
        start = int((ranges[-1] or "bytes=0-").removeprefix("bytes=").rstrip("-"))
        return httpx.Response(206 if start else 200, content=DATA[start:])

    (tmp_path / "law.part").write_bytes(DATA[:1500])
    target = tmp_path / "law.tar"
    download("https://x.test/law", SHA, target, say=str, client=_client(httpx.MockTransport(serve)))

    assert target.read_bytes() == DATA
    assert ranges == ["bytes=1500-", "bytes=1500-"]


def test_server_without_ranges_starts_over(tmp_path: Path) -> None:
    (tmp_path / "law.part").write_bytes(b"old")
    transport = httpx.MockTransport(lambda _: httpx.Response(200, content=DATA))
    download("https://x.test/law", SHA, tmp_path / "law.tar", say=str, client=_client(transport))

    assert (tmp_path / "law.tar").read_bytes() == DATA


@pytest.mark.parametrize(
    ("response", "message"),
    [(httpx.Response(200, content=b"tampered"), "correctly"), (httpx.Response(404), "404")],
)
def test_wrong_or_missing_file_is_refused(
    tmp_path: Path, response: httpx.Response, message: str
) -> None:
    transport = httpx.MockTransport(lambda _: response)

    with pytest.raises(PackageError, match=message):
        download("https://x.test/a", SHA, tmp_path / "a.tar", say=str, client=_client(transport))
    assert not (tmp_path / "a.tar").exists()
