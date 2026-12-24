"""First run: load the law and the search models. Safe to run again; finished steps are skipped.

docker compose run --rm setup
"""

import asyncio
import sys
from pathlib import Path

from kaghaz.core.config import Settings, get_settings
from kaghaz.ml.embedder import SentenceTransformerEmbedder
from kaghaz.ml.reranker import CrossEncoderReranker
from kaghaz.storage.files import FileStore
from kaghaz_worker.bundle import (
    PackageError,
    describe,
    download,
    export_package,
    file_sha256,
    has_law,
    import_package,
)

PACKAGE = "kaghaz-law-2026-12.tar"
PACKAGE_URL = f"https://github.com/Ahsan-Faraz/Kaghaz/releases/download/law-2026-12/{PACKAGE}"
PACKAGE_SHA256 = "483d8f8d12520fe1fdb66055b3fa67ac1658604eba81ce402de457a94c72036b"


def _say(message: str) -> None:
    print(message, flush=True)  # noqa: T201  # reason: this is the program's output


def ingest_dsn(settings: Settings) -> str:
    """The corpus role's address, in the form asyncpg reads."""
    if settings.ingest_database_url is None:
        raise PackageError("KAGHAZ_INGEST_DATABASE_URL is not set.")
    return str(settings.ingest_database_url).replace("postgresql+asyncpg://", "postgresql://", 1)


def load_law(settings: Settings, *, local: Path) -> None:
    """Load the law package, from ``local`` if someone already has the file."""
    dsn = ingest_dsn(settings)
    if asyncio.run(has_law(dsn)):
        _say("1 of 2  The law is already loaded.")
        return
    package = local / PACKAGE
    downloaded = None
    if package.exists():
        _say(f"1 of 2  Loading the law from {package.name}.")
        if file_sha256(package) != PACKAGE_SHA256:
            raise PackageError(f"{package.name} is damaged or for another version. Delete it.")
    else:
        _say("1 of 2  Downloading the law (15 documents, ready to search).")
        package = downloaded = Path(settings.storage_dir) / "tmp" / PACKAGE
        package.parent.mkdir(parents=True, exist_ok=True)
        download(PACKAGE_URL, PACKAGE_SHA256, package, say=_say)
        _say("        Loading it into the database.")
    manifest = asyncio.run(import_package(dsn, FileStore(settings.storage_dir), package))
    if downloaded:
        downloaded.unlink()
    _say(f"        Loaded {describe(manifest)}")


def load_models(settings: Settings) -> None:
    """Download the two search models (about 4.6 GB) unless they are here already."""
    _say("2 of 2  Checking the search models. The first time, this downloads about 4.6 GB.")
    SentenceTransformerEmbedder(settings.embedding_model)
    CrossEncoderReranker(settings.reranker_model)
    _say("        Ready.")


def main() -> None:
    """Entry point for ``kaghaz-setup``."""
    settings = get_settings()
    try:
        load_law(settings, local=Path("/package"))
        load_models(settings)
    except PackageError as exc:
        _say(f"\nSetup stopped: {exc}")
        sys.exit(1)


def export(target: Path) -> None:
    """Write the law package (maintainer only) and print the checksum to pin above."""
    settings = get_settings()
    store = FileStore(settings.storage_dir)
    manifest = asyncio.run(export_package(ingest_dsn(settings), store, target))
    _say(
        f"{describe(manifest)}\n{target.stat().st_size / 1e6:.0f} MB  sha256 {file_sha256(target)}"
    )
