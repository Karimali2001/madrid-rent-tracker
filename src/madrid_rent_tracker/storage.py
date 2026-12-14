"""Read and write the tracker data on disk."""

import csv
import json
import os
import re
from datetime import datetime
from pathlib import Path

from .records import FLAT_FIELDS, clean_record, flatten_record


DATA_FILE = Path("data/listings.json")
EXPORT_FILE = Path("exports/listings.csv")


def _json_array(contents: bytes, description: str) -> list:
    """Read a UTF-8 JSON array and keep the path in any error."""
    try:
        text = contents.decode("utf-8")
        # Ignore brackets inside strings. A listing needs only three levels of nesting.
        structure = re.sub(r'"([^"\\]|\\.)*"', "", text)
        depth = 0
        for bracket in re.findall(r"[\[\]{}]", structure):
            if bracket in "[{":
                depth += 1
                if depth > 100:
                    raise ValueError("JSON has too many nested lists or objects")
            else:
                depth -= 1
        rows = json.loads(text)
    except ValueError as error:
        raise ValueError(f"{description} ({error}).") from error
    if not isinstance(rows, list):
        raise ValueError(f"{description} (expected a JSON array).")
    return rows


def _unique_listing(row: object, listings: dict[int, dict]) -> dict:
    """Validate a row and reject IDs already present in the destination."""
    record = clean_record(row)
    if record["id"] in listings:
        raise ValueError(f"Duplicate listing ID {record['id']}.")
    return record


def _store_listings(contents: bytes, path: Path) -> dict[int, dict]:
    """Read a complete store, stopping on invalid records or duplicate IDs."""
    description = f"Data file {path} is corrupt"
    listings = {}
    for number, row in enumerate(_json_array(contents, description), start=1):
        try:
            record = _unique_listing(row, listings)
        except ValueError as error:
            raise ValueError(f"{description} at row {number}. {error}") from error
        listings[record["id"]] = record
    return listings


def load_listings(path: Path = DATA_FILE) -> dict[int, dict]:
    """Load listings by ID. A missing file means the tracker is empty."""
    try:
        with open(path, "rb") as file:
            contents = file.read()
    except FileNotFoundError:
        return {}
    return _store_listings(contents, path)


def _draft_path(path: Path) -> Path:
    """Name the draft beside the destination so it can be renamed in one step."""
    return Path(f"{path}.tmp")


def _open_draft(path: Path) -> tuple:
    """Create a fresh draft before writing JSON or CSV."""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    draft = _draft_path(path)
    try:
        file = open(draft, "x", encoding="utf-8", newline="")
    except OSError as error:
        if draft.exists():
            message = f"Temporary file {draft} already exists. Try again after the write finishes."
            raise ValueError(message) from error
        raise
    return draft, file


def save_listings(
    listings: dict[int, dict], path: Path = DATA_FILE, previous: dict[int, dict] | None = None
) -> None:
    """Save a JSON array ordered by ID, checking the original listings before replacing it."""
    rows = [listings[listing_id] for listing_id in sorted(listings)]
    draft, file = _open_draft(path)
    try:
        with file:
            if previous is not None and load_listings(path) != previous:
                raise ValueError("The listings changed during this command. Run the command again.")
            json.dump(rows, file, indent=2)
            file.write("\n")
        os.replace(draft, path)
    except (OSError, ValueError, TypeError, KeyboardInterrupt):
        os.replace(draft, f"{draft}.failed")
        raise


def import_listings(source: Path, path: Path = DATA_FILE) -> tuple[int, list[str]]:
    """Add valid rows in one save and return the count and reasons for skips."""
    with open(source, "rb") as file:
        rows = _json_array(file.read(), f"Import file {source} is invalid")
    original = load_listings(path)
    listings = {**original}
    problems = []
    imported = 0
    for number, row in enumerate(rows, start=1):
        try:
            record = _unique_listing(row, listings)
        except ValueError as error:
            problems.append(f"Row {number} skipped. {error}")
            continue
        listings[record["id"]] = record
        imported += 1
    if imported:
        save_listings(listings, path, previous=original)
    return imported, problems


def export_csv(path: Path, rows: list[dict], fields: tuple | list) -> Path:
    """Write named columns and rows as UTF-8 CSV."""
    draft, file = _open_draft(path)
    try:
        with file:
            writer = csv.DictWriter(file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(draft, path)
    except (OSError, ValueError, TypeError, KeyboardInterrupt):
        os.replace(draft, f"{draft}.failed")
        raise
    return path


def export_listings(path: Path = EXPORT_FILE, data_file: Path = DATA_FILE) -> Path:
    """Export every listing with one column for each field in the schema."""
    reserved_names = (data_file.name.lower(), _draft_path(data_file).name.lower())
    if path.name.lower() in reserved_names:
        raise ValueError("Choose a CSV output path outside the tracker data and temporary files.")
    listings = load_listings(data_file)
    if path.exists():
        with open(path, "rb") as file:
            if file.read().strip()[:1] == b"[":
                raise ValueError("Choose a CSV output path that does not contain a listing store.")
    rows = [flatten_record(listings[key]) for key in sorted(listings)]
    return export_csv(path, rows, FLAT_FIELDS)


def backup(path: Path = DATA_FILE) -> Path:
    """Save an exact snapshot of a valid store in the adjacent backups directory."""
    try:
        with open(path, "rb") as file:
            contents = file.read()
    except FileNotFoundError as error:
        raise ValueError("Nothing to back up yet. Add or import a listing first.") from error
    _store_listings(contents, path)

    directory = Path(os.path.dirname(path) or ".") / "backups"
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    base_name = f"{path.stem}_{stamp}"
    destination = directory / f"{base_name}.json"
    counter = 1
    while True:
        try:
            file = open(destination, "xb")
            break
        except OSError:
            if not destination.exists():
                raise
            destination = directory / f"{base_name}_{counter}.json"
            counter += 1
    try:
        with file:
            file.write(contents)
    except (OSError, KeyboardInterrupt):
        os.replace(destination, f"{destination}.failed")
        raise
    return destination
