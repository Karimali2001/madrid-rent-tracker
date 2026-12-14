"""What each command does: add, list, show, update, delete."""

import argparse
import json

from madrid_rent_tracker import storage
from madrid_rent_tracker.models import Listing
from madrid_rent_tracker.validators import (
    normalize_district,
    normalize_location,
    normalize_property_type,
    validate_listing_dict,
)

# Where each option goes inside the listing dictionary.
MAIN_FIELDS = ["kind", "source", "url", "date_seen", "status", "price", "bills_included", "min_months"]
GROUPS = {
    "location": ["barrio", "district"],
    "layout": ["property_type", "size_m2", "rooms", "bathrooms", "floor", "exterior"],
    "features": ["lift", "furnished", "air_conditioning", "terrace", "parking"],
}


def find_listing(listings: dict[int, dict], listing_id: int) -> dict:
    """Return one listing, or a clear error if the ID does not exist."""
    if listing_id not in listings:
        raise ValueError(f"No listing with ID {listing_id}.")
    return listings[listing_id]


def apply_options(record: dict, args: argparse.Namespace) -> dict:
    """Copy the options the user typed into the listing, then validate it."""
    options = vars(args)

    for name in MAIN_FIELDS:
        if options[name] is not None:
            record[name] = options[name]

    for group, names in GROUPS.items():
        for name in names:
            if options[name] is not None:
                record[group][name] = options[name]

    # New barrio without a district: let the validator find the right district.
    if args.barrio is not None and args.district is None:
        record["location"]["district"] = None

    if record["kind"] == "long-term":
        if args.bills_included is not None or args.min_months is not None:
            raise ValueError("Bills included and minimum months are only for seasonal rentals.")

    return validate_listing_dict(record)


def add_listing(args: argparse.Namespace) -> None:
    """Create a listing with the next free ID and save it."""
    listings = storage.load_listings()
    new_id = max(listings, default=0) + 1
    record = {
        "id": new_id,
        "source": "manual",
        "location": {},
        "layout": {"property_type": "piso"},
        "features": {},
    }
    listings[new_id] = apply_options(record, args)
    storage.save_listings(listings)
    print(f"Added {Listing.from_dict(listings[new_id])}")


def list_listings(args: argparse.Namespace) -> None:
    """Print every listing that passes the filters."""
    filters = vars(args)
    if args.district is not None:
        filters["district"] = normalize_district(args.district)
    if args.barrio is not None:
        filters["barrio"] = normalize_location(args.barrio)["barrio"]
    if args.type is not None:
        filters["type"] = normalize_property_type(args.type)

    found = []
    for record in storage.load_listings().values():
        listing = Listing.from_dict(record)
        if listing.matches(filters):
            found.append(listing)

    if args.sort == "price":
        found = sorted(found, key=lambda listing: listing.price)
    if args.sort == "price_m2":
        found = sorted(found, key=lambda listing: listing.price_per_m2())

    if not found:
        print("No listings found.")
    for listing in found:
        print(f"{listing.describe()} | {listing.status}")


def show_listing(args: argparse.Namespace) -> None:
    """Print every field of one listing."""
    record = find_listing(storage.load_listings(), args.id)
    print(json.dumps(record, indent=2, ensure_ascii=False))


def update_listing(args: argparse.Namespace) -> None:
    """Change only the fields the user typed, then save."""
    listings = storage.load_listings()
    record = find_listing(listings, args.id)
    listings[args.id] = apply_options(record, args)
    storage.save_listings(listings)
    print(f"Updated {Listing.from_dict(listings[args.id])}")


def delete_listing(args: argparse.Namespace) -> None:
    """Remove one listing and save."""
    listings = storage.load_listings()
    find_listing(listings, args.id)
    del listings[args.id]
    storage.save_listings(listings)
    print(f"Deleted listing #{args.id}.")