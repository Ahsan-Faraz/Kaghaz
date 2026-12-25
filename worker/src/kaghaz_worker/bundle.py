"""The ready-made law package: the searchable index and the exact PDFs it was built from.

Reading 7,000 pages and embedding them takes a laptop many hours, and FBR replaces or removes
its files, so a newcomer could not rebuild the same index. The package is a tar with one binary
COPY file per table, the PDFs, and a manifest. Only published law can be in it: it is written and
read as ``kaghaz_ingest``, which row-level security limits to rows without a tenant.
"""

import gzip
import hashlib
import json
import tarfile
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import IO

import asyncpg  # type: ignore[import-untyped]
import httpx
from pydantic import BaseModel, ConfigDict

from kaghaz.storage.files import FileStore, storage_key

FORMAT = 1
# In this order: rows point back at documents.
TABLES = ("documents", "pages", "page_lines", "chunks")
# Published judgments stay out: they are not law, and FBR's copying terms are not settled (D-071).
_NOT_LAW = "(SELECT id FROM documents WHERE kind = 'judgment')"
_MANIFEST = "manifest.json"
_CHUNK = 1 << 20
_TRIES = 20


class TableInfo(BaseModel):
    """Columns and row count of one packed table."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    columns: list[str]
    rows: int


class PackageManifest(BaseModel):
    """What the package holds."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    format: int
    postgres: int  # major version: binary COPY is only promised within one
    tables: dict[str, TableInfo]
    files: list[str]  # sha256 of every PDF


class PackageError(Exception):
    """The package cannot be used; the message is for the person running the setup."""


def file_sha256(path: Path) -> str:
    """Checksum of a file, read in pieces."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


async def export_package(dsn: str, store: FileStore, target: Path) -> PackageManifest:
    """Write the public law corpus to ``target``."""
    connection = await asyncpg.connect(dsn)
    try:
        with (
            tempfile.TemporaryDirectory(dir=target.parent) as folder,
            tarfile.open(target, "w") as tar,
        ):
            tables: dict[str, TableInfo] = {}
            # One snapshot, so the tables fit together.
            async with connection.transaction(isolation="repeatable_read", readonly=True):
                for table in TABLES:
                    packed = Path(folder) / f"{table}.copy.gz"
                    tables[table] = await _dump(connection, table, packed)
                    tar.add(packed, f"tables/{packed.name}")
                hashes = await connection.fetch(
                    "SELECT encode(sha256, 'hex') AS sha FROM documents"
                    " WHERE tenant_id IS NULL AND kind <> 'judgment' ORDER BY sha"
                )
            files = [row["sha"] for row in hashes]
            for sha in files:
                tar.add(store.path(storage_key(None, sha)), f"files/{sha}.pdf")
            manifest = PackageManifest(
                format=FORMAT,
                postgres=connection.get_server_version().major,
                tables=tables,
                files=files,
            )
            listing = Path(folder) / _MANIFEST
            listing.write_text(manifest.model_dump_json(indent=1), encoding="utf-8")
            tar.add(listing, _MANIFEST)
            return manifest
    finally:
        await connection.close()


async def _dump(connection: asyncpg.Connection, table: str, target: Path) -> TableInfo:
    rows = await connection.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public'"
        " AND table_name = $1 AND is_generated = 'NEVER' ORDER BY ordinal_position",
        table,
    )
    columns = [row["column_name"] for row in rows]
    # Names come from the catalogue and the constant above, never from input.
    key = "id" if table == "documents" else "document_id"
    query = (
        f"SELECT {_names(columns)} FROM {table}"  # noqa: S608
        f" WHERE tenant_id IS NULL AND {key} NOT IN {_NOT_LAW}"
    )
    with gzip.open(target, "wb") as file:
        status = await connection.copy_from_query(query, output=file, format="binary")
    return TableInfo(columns=columns, rows=int(status.split()[-1]))


async def has_law(dsn: str) -> bool:
    """Whether the database already holds published law."""
    connection = await asyncpg.connect(dsn)
    try:
        return bool(
            await connection.fetchval(
                "SELECT EXISTS (SELECT 1 FROM documents"
                " WHERE tenant_id IS NULL AND kind <> 'judgment')"
            )
        )
    finally:
        await connection.close()


async def import_package(dsn: str, store: FileStore, package: Path) -> PackageManifest:
    """Load a package into an empty corpus. Everything or nothing is written to the database.

    Raises:
        PackageError: The package is damaged or does not fit this database.
    """
    connection = await asyncpg.connect(dsn)
    try:
        with tarfile.open(package, "r:") as tar:
            manifest = PackageManifest.model_validate_json(_member(tar, _MANIFEST).read())
            major = connection.get_server_version().major
            if (manifest.format, manifest.postgres) != (FORMAT, major):
                raise PackageError(
                    f"The law package is for PostgreSQL {manifest.postgres}, not {major}."
                )
            for sha in manifest.files:
                _store_file(store, _member(tar, f"files/{sha}.pdf"), sha)
            async with connection.transaction():
                for table in TABLES:
                    source = _member(tar, f"tables/{table}.copy.gz")
                    await _load(connection, table, manifest.tables[table], source)
        return manifest
    finally:
        await connection.close()


def _member(tar: tarfile.TarFile, name: str) -> IO[bytes]:
    """A file inside the package, by its expected name. Nothing is unpacked to a given path."""
    try:
        file = tar.extractfile(name)
    except KeyError:
        file = None
    if file is None:
        raise PackageError(f"The law package has no {name}.")
    return file


def _store_file(store: FileStore, source: IO[bytes], sha: str) -> None:
    digest = hashlib.sha256()
    with store.temp_file() as temporary:
        path = Path(temporary.name)
        while block := source.read(_CHUNK):
            digest.update(block)
            temporary.write(block)
    if digest.hexdigest() != sha:
        path.unlink()
        raise PackageError(f"The PDF {sha[:12]} in the law package is damaged.")
    store.put(path, storage_key(None, sha))


async def _load(
    connection: asyncpg.Connection, table: str, info: TableInfo, source: IO[bytes]
) -> None:
    known = await connection.fetch(
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = $1",
        table,
    )
    if unknown := set(info.columns) - {row["column_name"] for row in known}:
        raise PackageError(f"The law package is newer than the app: {table} has no {unknown}.")
    names = _names(info.columns)
    # COPY into a table with row-level security is not allowed; INSERT is, and is checked by it.
    await connection.execute(
        f"CREATE TEMP TABLE incoming ON COMMIT DROP AS SELECT {names} FROM {table} WITH NO DATA"  # noqa: S608
    )
    with gzip.open(source, "rb") as rows:
        await connection.copy_to_table(
            "incoming", source=rows, columns=info.columns, format="binary"
        )
    status = await connection.execute(
        f"INSERT INTO {table} ({names}) SELECT {names} FROM incoming"  # noqa: S608
    )
    await connection.execute("DROP TABLE incoming")
    if int(status.split()[-1]) != info.rows:
        raise PackageError(f"{table} is incomplete in the law package.")


def _names(columns: list[str]) -> str:
    return ", ".join('"' + column.replace('"', '""') + '"' for column in columns)


def download(
    url: str,
    sha256: str,
    target: Path,
    *,
    say: Callable[[str], None],
    client: httpx.Client | None = None,
) -> None:
    """Fetch a file, carrying on where an interrupted download stopped, and check it.

    Raises:
        PackageError: It could not be fetched, or its checksum is wrong.
    """
    part = target.with_suffix(".part")
    http = client or httpx.Client(timeout=30, follow_redirects=True)
    failures = 0
    with http:
        while True:
            before = part.stat().st_size if part.exists() else 0
            try:
                _fetch(http, url, part, say=say)
                break
            except httpx.HTTPStatusError as exc:
                raise PackageError(
                    f"The law package could not be downloaded ({exc.response.status_code})."
                ) from exc
            except httpx.HTTPError as exc:
                grew = part.exists() and part.stat().st_size > before
                failures = 0 if grew else failures + 1
                if failures >= _TRIES:
                    raise PackageError(
                        "The internet connection keeps failing. Run it again."
                    ) from exc
                say("Connection lost, carrying on in a few seconds.")
                time.sleep(min(2 * failures, 15) if client is None else 0)
    if file_sha256(part) != sha256:
        part.unlink()
        raise PackageError("The law package did not download correctly. Run the setup again.")
    part.replace(target)


def _fetch(client: httpx.Client, url: str, part: Path, *, say: Callable[[str], None]) -> None:
    have = part.stat().st_size if part.exists() else 0
    headers = {"Range": f"bytes={have}-"} if have else {}
    with client.stream("GET", url, headers=headers) as response:
        if have and response.status_code == httpx.codes.REQUESTED_RANGE_NOT_SATISFIABLE:
            return  # already complete; the checksum decides
        response.raise_for_status()
        if response.status_code != httpx.codes.PARTIAL_CONTENT:
            have = 0  # the server sent the whole file again
        total = have + int(response.headers.get("Content-Length", 0))
        shown = -1
        with part.open("ab" if have else "wb") as file:
            for block in response.iter_bytes(_CHUNK):
                file.write(block)
                have += len(block)
                if total and (tenth := have * 10 // total) != shown:
                    shown = tenth
                    say(f"  {have / 1e6:,.0f} of {total / 1e6:,.0f} MB")


def describe(manifest: PackageManifest) -> str:
    """One line about a package."""
    rows = {name: info.rows for name, info in manifest.tables.items()}
    return json.dumps({"files": len(manifest.files), **rows})
