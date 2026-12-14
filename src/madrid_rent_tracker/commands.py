"""Handle listing commands and keep terminal output out of storage."""

import argparse
import json
import sys
from datetime import datetime

from . import storage
from .records import FILTER_FEATURES, SEASONAL_FIELDS, apply_changes, select_records


OPTIONAL_OPTIONS = {
    "url": "URL",
    "floor": "INTEGER",
    "exterior": "YES/NO",
    "lift": "YES/NO",
    "furnished": "YES/NO",
    "air_conditioning": "YES/NO",
    "terrace": "YES/NO",
    "parking": "YES/NO",
    "bills_included": "YES/NO",
    "min_months": "INTEGER",
}


def _optional_value(field: str, text: str) -> str | int | bool | None:
    """Convert an optional answer, with 'unknown' clearing the field."""
    answer = text.strip().lower()
    if answer == "unknown":
        return None
    if field == "url":
        return text
    if field in ("floor", "min_months"):
        try:
            return int(answer)
        except ValueError as error:
            raise ValueError(f"{field} must be a whole number or 'unknown'.") from error
    if answer in ("yes", "y", "true"):
        return True
    if answer in ("no", "n", "false"):
        return False
    raise ValueError(f"{field} must be yes, no or unknown.")


def _prompt_for_options(changes: dict) -> None:
    """Ask about optional fields that the user left out."""
    for field, hint in OPTIONAL_OPTIONS.items():
        if field in changes:
            continue
        if field in SEASONAL_FIELDS and changes["kind"] != "seasonal":
            continue
        label = field.replace("_", " ").capitalize()
        while True:
            try:
                answer = input(f"{label} ({hint.lower()}, Enter to skip) ").strip()
            except EOFError:
                return
            if not answer:
                break
            try:
                changes[field] = _optional_value(field, answer)
            except ValueError as error:
                print(error, file=sys.stderr)
            else:
                break


def _changes(args: argparse.Namespace) -> dict:
    """Collect supplied options and distinguish an omitted field from 'unknown'."""
    fields = {
        "kind": args.kind, "barrio": args.barrio, "district": args.district,
        "price": args.price, "size_m2": args.size_m2, "rooms": args.rooms,
        "bathrooms": args.bathrooms, "property_type": args.property_type,
        "source": args.source, "status": args.status, "date_seen": args.date_seen,
        "url": args.url, "floor": args.floor, "exterior": args.exterior,
        "lift": args.lift, "furnished": args.furnished, "air_conditioning": args.air_conditioning,
        "terrace": args.terrace, "parking": args.parking,
        "bills_included": args.bills_included, "min_months": args.min_months,
    }
    changes = {field: value for field, value in fields.items() if value is not None}
    for field in OPTIONAL_OPTIONS:
        if field in changes:
            changes[field] = _optional_value(field, changes[field])
    return changes


def _lookup(listings: dict[int, dict], listing_id: int) -> dict:
    """Resolve a listing ID with a readable error for a missing ID."""
    if listing_id not in listings:
        raise ValueError(f"No listing with ID {listing_id}.")
    return listings[listing_id]


def add_listing(args: argparse.Namespace) -> None:
    """Add and save one listing, filling defaults for tracking fields."""
    changes = _changes(args)
    if not args.no_prompt:
        _prompt_for_options(changes)

    original = storage.load_listings(args.data_file)
    listing_id = max(original) + 1 if original else 1
    defaults = {
        "id": listing_id,
        "source": "manual",
        "date_seen": datetime.now().strftime("%Y-%m-%d"),
        "status": "seen",
        "layout": {"property_type": "piso"},
    }
    listings = {**original}
    listings[listing_id] = apply_changes(defaults, changes)
    storage.save_listings(listings, args.data_file, previous=original)
    print(f"Added listing #{listing_id}.")


def _floor_filter(text: str | None) -> int | None:
    """Read 'ground' or an exact floor number."""
    if text is None:
        return None
    value = text.strip().lower()
    if value == "ground":
        return 0
    if value in ("top", "middle"):
        raise ValueError("This filter needs building height. Use ground or an exact floor number.")
    try:
        return int(value)
    except ValueError as error:
        raise ValueError("Use ground or an exact floor number.") from error


def _feature_filter(text: str | None) -> list[str]:
    """Read the comma-separated feature names supplied to the list command."""
    if text is None:
        return []
    features = [part.strip().lower().replace("-", "_") for part in text.split(",")]
    unknown = set(features) - set(FILTER_FEATURES)
    if unknown:
        names = ", ".join(f"'{name}'" for name in sorted(unknown))
        raise ValueError(f"Unknown feature(s) {names}.")
    return features


def list_listings(args: argparse.Namespace) -> None:
    """Print listings matching the supplied filters."""
    filters = {
        "district": args.district, "barrio": args.barrio, "kind": args.kind,
        "property_type": args.property_type, "min_price": args.min_price,
        "max_price": args.max_price, "min_m2": args.min_m2, "max_m2": args.max_m2,
        "rooms": args.rooms, "bathrooms": args.bathrooms, "sort": args.sort,
        "with_features": _feature_filter(args.with_features), "floor": _floor_filter(args.floor),
    }
    listings = storage.load_listings(args.data_file)
    selected = select_records(list(listings.values()), filters)
    if not selected:
        print("No listings match.")
    for listing in selected:
        location, layout = listing["location"], listing["layout"]
        print(
            f"#{listing['id']}  {location['barrio']}, {location['district']}  "
            f"€{listing['price']}/mo  {layout['size_m2']} m²  {layout['rooms']} room(s)  "
            f"{listing['kind']}  {listing['status']}"
        )


def show_listing(args: argparse.Namespace) -> None:
    """Print all fields of one listing."""
    listing = _lookup(storage.load_listings(args.data_file), args.listing_id)
    print(json.dumps(listing, indent=2))


def update_listing(args: argparse.Namespace) -> None:
    """Change only the requested fields and save the complete listing."""
    changes = _changes(args)
    if not changes:
        raise ValueError("Provide at least one field to update.")
    original = storage.load_listings(args.data_file)
    current = _lookup(original, args.listing_id)
    listings = {**original}
    listings[args.listing_id] = apply_changes(current, changes)
    storage.save_listings(listings, args.data_file, previous=original)
    print(f"Updated listing #{args.listing_id}.")


def delete_listing(args: argparse.Namespace) -> None:
    """Delete one listing by ID and save the result."""
    original = storage.load_listings(args.data_file)
    _lookup(original, args.listing_id)
    listings = {**original}
    del listings[args.listing_id]
    storage.save_listings(listings, args.data_file, previous=original)
    print(f"Deleted listing #{args.listing_id}.")


def import_json(args: argparse.Namespace) -> None:
    """Import another JSON array and report each skipped row."""
    imported, problems = storage.import_listings(args.source_file, args.data_file)
    for problem in problems:
        print(problem, file=sys.stderr)
    print(f"Imported {imported} listing(s), skipped {len(problems)}.")


def export_listings(args: argparse.Namespace) -> None:
    """Export listings and print the resulting CSV path."""
    path = storage.export_listings(args.output, args.data_file)
    print(f"Exported listings to {path}.")


def backup_listings(args: argparse.Namespace) -> None:
    """Back up the active store and print the snapshot path."""
    path = storage.backup(args.data_file)
    print(f"Backup saved to {path}.")
