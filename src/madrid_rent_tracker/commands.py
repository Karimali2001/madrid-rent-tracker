"""Handle listing commands and keep terminal output out of storage."""

import argparse
import json
import sys
from collections.abc import Mapping
from datetime import date

from . import storage
from .records import FLAT_FIELDS, SEASONAL_FIELDS, Record, apply_changes, select_records


def _optional_text(text: str) -> str | None:
    """Use 'unknown' to clear an optional text field."""
    return None if text.strip().casefold() == "unknown" else text


def _optional_integer(text: str) -> int | None:
    """Read an optional whole number from a flag or prompt."""
    if _optional_text(text) is None:
        return None
    try:
        return int(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use a whole number or 'unknown'.") from error


def _optional_boolean(text: str) -> bool | None:
    """Read a yes, no or unknown answer from a flag or prompt."""
    answer = text.strip().casefold()
    if answer == "unknown":
        return None
    if answer in ("yes", "y", "true"):
        return True
    if answer in ("no", "n", "false"):
        return False
    raise argparse.ArgumentTypeError("Use yes, no or unknown.")


OPTIONAL_OPTIONS = {
    "url": (_optional_text, "URL"),
    "floor": (_optional_integer, "INTEGER"),
    "exterior": (_optional_boolean, "YES/NO"),
    "lift": (_optional_boolean, "YES/NO"),
    "furnished": (_optional_boolean, "YES/NO"),
    "air_conditioning": (_optional_boolean, "YES/NO"),
    "terrace": (_optional_boolean, "YES/NO"),
    "parking": (_optional_boolean, "YES/NO"),
    "bills_included": (_optional_boolean, "YES/NO"),
    "min_months": (_optional_integer, "INTEGER"),
}


def _prompt_for_options(changes: Record) -> None:
    """Ask about optional fields that the user left out."""
    for field, (convert, hint) in OPTIONAL_OPTIONS.items():
        if field in changes or (field in SEASONAL_FIELDS and changes["kind"] != "seasonal"):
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
                changes[field] = convert(answer)
            except argparse.ArgumentTypeError as error:
                print(error, file=sys.stderr)
            else:
                break


def _changes(args: argparse.Namespace) -> Record:
    """Collect only the listing flags explicitly passed by the user."""
    fields = vars(args)
    return {field: fields[field] for field in FLAT_FIELDS[1:] if field in fields}


def _lookup(listings: Mapping[int, Record], listing_id: int) -> Record:
    """Resolve a listing ID with a readable error for a missing ID."""
    try:
        return listings[listing_id]
    except KeyError as error:
        raise ValueError(f"No listing with ID {listing_id}.") from error


def add_listing(args: argparse.Namespace) -> None:
    """Add and save one listing, filling defaults for tracking fields."""
    changes = _changes(args)
    changes["kind"] = changes.get("kind") or args.rental_kind
    if sys.stdin.isatty() and not args.no_prompt:
        _prompt_for_options(changes)
    with storage.edit_listings(args.data_file) as listings:
        listing_id = max(listings, default=0) + 1
        defaults = {
            "id": listing_id,
            "source": "manual",
            "date_seen": date.today().isoformat(),
            "status": "seen",
            "layout": {"property_type": "piso"},
        }
        listings[listing_id] = apply_changes(defaults, changes)
        storage.save_listings(listings, args.data_file)
    print(f"Added listing #{listing_id}.")


def list_listings(args: argparse.Namespace) -> None:
    """Print listings matching the supplied filters."""
    listings = storage.load_listings(args.data_file)
    selected = select_records(listings.values(), vars(args))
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
    print(json.dumps(listing, indent=2, ensure_ascii=False))


def update_listing(args: argparse.Namespace) -> None:
    """Change only the requested fields and save the complete listing."""
    changes = _changes(args)
    if not changes:
        raise ValueError("Provide at least one field to update.")
    with storage.edit_listings(args.data_file) as listings:
        current = _lookup(listings, args.listing_id)
        listings[args.listing_id] = apply_changes(current, changes)
        storage.save_listings(listings, args.data_file)
    print(f"Updated listing #{args.listing_id}.")


def delete_listing(args: argparse.Namespace) -> None:
    """Delete one listing by ID and save the result."""
    with storage.edit_listings(args.data_file) as listings:
        _lookup(listings, args.listing_id)
        del listings[args.listing_id]
        storage.save_listings(listings, args.data_file)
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
