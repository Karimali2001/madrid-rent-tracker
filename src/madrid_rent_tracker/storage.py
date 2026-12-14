"""Read and write the tracker data on disk."""

import csv
import io
import json
import os
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .records import FLAT_FIELDS, Record, clean_record, flatten_record


DATA_FILE = Path("data/listings.json")
EXPORT_FILE = Path("exports/listings.csv")


def _json_array(contents: bytes, description: str) -> list[object]:
    """Decode a UTF-8 JSON array and keep the path in any error."""
    try:
        rows = json.loads(contents.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{description} ({error}).") from error
    if not isinstance(rows, list):
        raise ValueError(f"{description} (expected a JSON array).")
    return rows


def _unique_listing(row: object, listings: Mapping[int, Record]) -> Record:
    """Validate a row and reject IDs already present in the destination."""
    record = clean_record(row)
    if record["id"] in listings:
        raise ValueError(f"Duplicate listing ID {record['id']}.")
    return record


def _store_listings(contents: bytes, path: Path) -> dict[int, Record]:
    """Read a complete store, stopping on invalid records or duplicate IDs."""
    description = f"Data file {path} is corrupt"
    listings: dict[int, Record] = {}
    for number, row in enumerate(_json_array(contents, description), start=1):
        try:
            record = _unique_listing(row, listings)
        except ValueError as error:
            raise ValueError(f"{description} at row {number}. {error}") from error
        listings[record["id"]] = record
    return listings


def load_listings(path: Path = DATA_FILE) -> dict[int, Record]:
    """Load listings by ID. A missing file means the tracker is empty."""
    try:
        contents = path.read_bytes()
    except FileNotFoundError:
        return {}
    return _store_listings(contents, path)


def _atomic_write(path: Path, contents: bytes) -> None:
    """Write a complete file before replacing the destination."""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False)
    temporary_path = Path(temporary.name)
    try:
        with temporary:
            temporary.write(contents)
            temporary.flush()
            os.fsync(temporary.fileno())
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def save_listings(listings: Mapping[int, Record], path: Path = DATA_FILE) -> None:
    """Save validated listings as a JSON array ordered by ID."""
    rows = [listings[listing_id] for listing_id in sorted(listings)]
    contents = json.dumps(rows, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    _atomic_write(path, contents.encode("utf-8"))


def _lock_file(path: Path) -> Path:
    """Derive a single lock file even when the data path is a symlink."""
    resolved = path.resolve()
    return resolved.with_name(f"{resolved.name}.lock")


@contextmanager
def _store_lock(path: Path) -> Iterator[None]:
    """Serialize writers across processes and release the lock on close."""
    lock_path = _lock_file(path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as lock_file:
        if os.name == "nt":
            import msvcrt

            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
        yield


@contextmanager
def edit_listings(path: Path = DATA_FILE) -> Iterator[dict[int, Record]]:
    """Hold the store lock while a command loads, edits and saves listings."""
    with _store_lock(path):
        yield load_listings(path)


def import_listings(source: Path, path: Path = DATA_FILE) -> tuple[int, list[str]]:
    """Add valid rows in one save and return the count and reasons for skips."""
    rows = _json_array(source.read_bytes(), f"Import file {source} is invalid")
    problems = []
    imported = 0
    with edit_listings(path) as listings:
        for number, row in enumerate(rows, start=1):
            try:
                record = _unique_listing(row, listings)
            except ValueError as error:
                problems.append(f"Row {number} skipped. {error}")
                continue
            listings[record["id"]] = record
            imported += 1
        if imported:
            save_listings(listings, path)
    return imported, problems


def export_csv(path: Path, rows: Iterable[Mapping[str, object]], fields: Sequence[str]) -> Path:
    """Write named columns and rows as UTF-8 CSV."""
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
    _atomic_write(path, buffer.getvalue().encode("utf-8"))
    return path


def export_listings(path: Path = EXPORT_FILE, data_file: Path = DATA_FILE) -> Path:
    """Export every listing with one column for each field in the schema."""
    if path.resolve() in (data_file.resolve(), _lock_file(data_file).resolve()):
        raise ValueError("Choose a CSV output path outside the tracker data and lock files.")
    listings = load_listings(data_file)
    rows = (flatten_record(listings[key]) for key in sorted(listings))
    return export_csv(path, rows, FLAT_FIELDS)


def backup(path: Path = DATA_FILE) -> Path:
    """Save an exact snapshot of a valid store in the adjacent backups directory."""
    with _store_lock(path):
        try:
            contents = path.read_bytes()
        except FileNotFoundError as error:
            raise ValueError("Nothing to back up yet. Add or import a listing first.") from error
        _store_listings(contents, path)
        directory = path.parent / "backups"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        base_name = f"{path.stem}_{stamp}"
        destination = directory / f"{base_name}.json"
        counter = 1
        while destination.exists() or destination.is_symlink():
            destination = directory / f"{base_name}_{counter}.json"
            counter += 1
        _atomic_write(destination, contents)
    return destination
