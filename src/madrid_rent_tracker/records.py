"""Work with the team's serialized listing format at the CLI boundary."""

from collections.abc import Iterable, Mapping
from datetime import date
from fractions import Fraction
from typing import Any
from unicodedata import combining, normalize
from urllib.parse import urlsplit

from .validators import normalize_district, normalize_location


Record = dict[str, Any]
KINDS = ("long-term", "seasonal")
STATUSES = ("seen", "contacted", "visited", "rejected")
PROPERTY_TYPES = (
    "piso", "apartamento", "ático", "dúplex", "estudio", "casa", "chalet", "casa o chalet",
)

ROOT_FIELDS = ("id", "kind", "source", "url", "date_seen", "status", "price")
GROUP_FIELDS = {
    "location": ("barrio", "district"),
    "layout": ("property_type", "size_m2", "rooms", "bathrooms", "floor", "exterior"),
    "features": ("lift", "furnished", "air_conditioning", "terrace", "parking"),
}
SEASONAL_FIELDS = ("bills_included", "min_months")
FLAT_FIELDS = (
    *ROOT_FIELDS, *GROUP_FIELDS["location"], *GROUP_FIELDS["layout"],
    *GROUP_FIELDS["features"], *SEASONAL_FIELDS,
)
FILTER_FEATURES = (*GROUP_FIELDS["features"], "exterior")




def text_key(value: str) -> str:
    """Make a case-, accent- and whitespace-independent comparison key."""
    collapsed = " ".join(value.casefold().split())
    return "".join(char for char in normalize("NFKD", collapsed) if not combining(char))


def _object(value: object, field: str, allowed: Iterable[str]) -> Record:
    """Check that the value is a JSON object with the agreed keys."""
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a JSON object.")
    unexpected = value.keys() - set(allowed)
    if unexpected:
        names = ", ".join(sorted(unexpected))
        raise ValueError(f"Unknown field(s) in {field} ({names}).")
    return value


def _text(value: object, field: str) -> str:
    """Return trimmed text and reject empty or missing values."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be nonempty text.")
    text = value.strip()
    try:
        text.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError(f"{field} contains invalid Unicode.") from error
    return text


def _choice(value: object, field: str, choices: Iterable[str]) -> str:
    """Return the canonical spelling of a known value."""
    key = text_key(_text(value, field))
    for choice in choices:
        if text_key(choice) == key:
            return choice
    raise ValueError(f"Unknown {field} {value!r}. Expected one of {', '.join(choices)}.")


def _integer(
    value: object, field: str, *, minimum: int | None = None, maximum: int | None = None
) -> int:
    """Check an integer field, including its bounds when specified."""
    if type(value) is not int:
        raise ValueError(f"{field} must be an integer.")
    if minimum is not None and value < minimum:
        raise ValueError(f"{field} must be at least {minimum}.")
    if maximum is not None and value > maximum:
        raise ValueError(f"{field} must be at most {maximum}.")
    return value


def _boolean(value: object, field: str) -> bool | None:
    """Allow true, false or null in an optional boolean field."""
    if value is not None and not isinstance(value, bool):
        raise ValueError(f"{field} must be true, false or null.")
    return value


def _date(value: object) -> str:
    """Read an actual calendar date in YYYY-MM-DD format."""
    text = _text(value, "date_seen")
    message = "date_seen must be a real date in YYYY-MM-DD format."
    try:
        parsed = date.fromisoformat(text)
    except ValueError as error:
        raise ValueError(message) from error
    if parsed.isoformat() != text:
        raise ValueError(message)
    return text


def _url(value: object) -> str | None:
    """Check an optional web URL, allowing a bare domain with a path."""
    if value is None:
        return None
    text = _text(value, "url")
    try:
        target = urlsplit(text if "://" in text else f"//{text}")
        port = target.port
    except ValueError as error:
        raise ValueError(f"url is invalid ({error}).") from error

    if (
        target.scheme not in ("", "http", "https")
        or not target.hostname
        or (not target.scheme and "." not in target.hostname)
        or target.username is not None
        or port == 0
        or any(char.isspace() for char in text)
    ):
        raise ValueError("url must be a web address.")
    return text


def clean_record(value: object) -> Record:
    """Validate a serialized listing and fill missing optional fields with null."""
    listing = _object(value, "listing", (*ROOT_FIELDS, *GROUP_FIELDS, *SEASONAL_FIELDS))
    kind = _choice(listing.get("kind"), "kind", KINDS)
    location = _object(listing.get("location"), "location", GROUP_FIELDS["location"])
    layout = _object(listing.get("layout"), "layout", GROUP_FIELDS["layout"])
    features = _object(listing.get("features", {}), "features", GROUP_FIELDS["features"])
    floor = layout.get("floor")
    record = {
        "id": _integer(listing.get("id"), "id", minimum=1),
        "kind": kind,
        "source": _text(listing.get("source"), "source"),
        "url": _url(listing.get("url")),
        "date_seen": _date(listing.get("date_seen")),
        "status": _choice(listing.get("status"), "status", STATUSES),
        "price": _integer(listing.get("price"), "price", minimum=1),
        "location": normalize_location(location.get("barrio"), location.get("district")),
        "layout": {
            "property_type": _choice(layout.get("property_type"), "property type", PROPERTY_TYPES),
            "size_m2": _integer(layout.get("size_m2"), "size_m2", minimum=1),
            "rooms": _integer(layout.get("rooms"), "rooms", minimum=0),
            "bathrooms": _integer(layout.get("bathrooms"), "bathrooms", minimum=1),
            "floor": _integer(floor, "floor") if floor is not None else None,
            "exterior": _boolean(layout.get("exterior"), "exterior"),
        },
        "features": {name: _boolean(features.get(name), name) for name in GROUP_FIELDS["features"]},
    }

    bills = listing.get("bills_included")
    min_months = listing.get("min_months")
    if kind == "seasonal":
        record["bills_included"] = _boolean(bills, "bills_included")
        record["min_months"] = (
            _integer(min_months, "min_months", minimum=1, maximum=11)
            if min_months is not None else None
        )
    elif bills is not None or min_months is not None:
        raise ValueError("bills_included and min_months apply to seasonal listings only.")
    return record


def apply_changes(current: Record, changes: Record) -> Record:
    """Merge CLI fields without replacing untouched parts of a listing."""
    editable = ROOT_FIELDS[1:] + SEASONAL_FIELDS
    listing = current | {field: changes[field] for field in editable if field in changes}
    for group, fields in GROUP_FIELDS.items():
        listing[group] = current.get(group, {}) | {
            field: changes[field] for field in fields if field in changes
        }

    if "barrio" in changes and "district" not in changes:
        barrio = _text(changes["barrio"], "barrio")
        previous_barrio = current.get("location", {}).get("barrio", "")
        if text_key(barrio) != text_key(previous_barrio):
            listing["location"].pop("district", None)
    if changes.get("kind") == "long-term":
        for field in SEASONAL_FIELDS:
            if field not in changes:
                listing.pop(field, None)
    return clean_record(listing)


def flatten_record(record: Record) -> Record:
    """Flatten the single-level field groups for filters and CSV columns."""
    flat = {field: record[field] for field in ROOT_FIELDS}
    for group in GROUP_FIELDS:
        flat.update(record[group])
    flat.update({field: record.get(field) for field in SEASONAL_FIELDS})
    return flat


def select_records(listings: Iterable[Record], filters: Mapping[str, Any]) -> list[Record]:
    """Apply all supplied filters and sort the matching listings."""
    if filters.get("district") is not None:
        normalize_district(filters["district"])
    if filters.get("property_type") is not None:
        _choice(filters["property_type"], "property type", PROPERTY_TYPES)
    text_filters = {
        field: text_key(_text(filters[field], field))
        for field in ("district", "barrio", "property_type") if filters.get(field) is not None
    }
    exact_filters = {
        field: filters[field] for field in ("kind", "floor") if filters.get(field) is not None
    }
    if filters.get("rooms") == 0:
        exact_filters["rooms"] = 0
    ranges = (
        ("price", filters.get("min_price"), filters.get("max_price")),
        ("size_m2", filters.get("min_m2"), filters.get("max_m2")),
        ("rooms", filters.get("rooms"), None),
        ("bathrooms", filters.get("bathrooms"), None),
    )
    for field, minimum, maximum in ranges:
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError(f"Minimum {field} must be at most the maximum.")

    def matches(record: Record) -> bool:
        """Check exact, range and feature filters together."""
        flat = flatten_record(record)
        return (
            all(text_key(flat[key]) == value for key, value in text_filters.items())
            and all(flat[key] == value for key, value in exact_filters.items())
            and all(
                (minimum is None or flat[key] >= minimum)
                and (maximum is None or flat[key] <= maximum)
                for key, minimum, maximum in ranges
            )
            and all(flat[key] is True for key in filters.get("with_features", ()))
        )

    order = filters.get("sort", "id")
    keys = {
        "id": lambda record: record["id"],
        "price": lambda record: (record["price"], record["id"]),
        "price_m2": lambda record: (
            Fraction(record["price"], record["layout"]["size_m2"]), record["id"]
        ),
        "size": lambda record: (record["layout"]["size_m2"], record["id"]),
        "newest": lambda record: (
            -date.fromisoformat(record["date_seen"]).toordinal(), record["id"]
        ),
    }
    return sorted((record for record in listings if matches(record)), key=keys[order])
