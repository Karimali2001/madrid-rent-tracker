"""Load and save records.json, CSV export, backups."""

import csv
import json
from datetime import datetime
from pathlib import Path

from madrid_rent_tracker.validators import validate_listing_dict

DATA_FILE = Path("data/records.json")
BACKUP_DIR = Path("data/backups")
EXPORT_FILE = Path("exports/listings.csv")

CSV_COLUMNS = [
    "id", "kind", "source", "url", "date_seen", "status", "price",
    "barrio", "district",
    "property_type", "size_m2", "rooms", "bathrooms", "floor", "exterior",
    "lift", "furnished", "air_conditioning", "terrace", "parking",
    "bills_included", "min_months",
]


def load_listings() -> dict[int, dict]:
    """Read the JSON file and return the listings by ID."""
    if not DATA_FILE.exists():
        return {}

    try:
        with open(DATA_FILE, encoding="utf-8") as file:
            rows = json.load(file)
    except json.JSONDecodeError:
        raise ValueError(f"{DATA_FILE} is broken. Restore a copy from data/backups")

    if not isinstance(rows, list):
        raise ValueError(f"{DATA_FILE} must contain a list of listings.")

    listings = {}
    for row in rows:
        record = validate_listing_dict(row)
        if "id" not in record:
            raise ValueError(f"A listing in {DATA_FILE} has no ID.")
        if record["id"] in listings:
            raise ValueError(f"ID {record['id']} is repeated in {DATA_FILE}.")
        listings[record["id"]] = record
    return listings


def save_listings(listings: dict[int, dict]) -> None:
    """Write every listing to the JSON file."""
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)
    rows = list(listings.values())
    with open(DATA_FILE, "w", encoding="utf-8") as file:
        json.dump(rows, file, indent=2, ensure_ascii=False)


def backup() -> Path:
    """Copy the data file to data/backups with the date and time in its name."""
    if not DATA_FILE.exists():
        raise ValueError("Nothing to back up yet. Add a listing first.")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = BACKUP_DIR / f"records_{stamp}.json"

    with open(DATA_FILE, encoding="utf-8") as file:
        text = file.read()

    with open(target, "w", encoding="utf-8") as file:
        file.write(text)

    return target


def flatten(record: dict) -> dict:
    """Turn a nested listing into one flat row for the CSV."""
    row = {}
    for name, value in record.items():
        if isinstance(value, dict):
            row.update(value)
        else:
            row[name] = value
    return row


def export_csv(listings: dict[int, dict]) -> Path:
    """Write one CSV row per listing."""
    EXPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(EXPORT_FILE, "w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for record in listings.values():
            writer.writerow(flatten(record))
    return EXPORT_FILE