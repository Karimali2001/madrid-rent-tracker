"""Work with the team's serialized listing format at the CLI boundary."""

import re

from .validators import normalize_district, normalize_location, parse_date, strip_accents_and_case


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
    ROOT_FIELDS + GROUP_FIELDS["location"] + GROUP_FIELDS["layout"]
    + GROUP_FIELDS["features"] + SEASONAL_FIELDS
)
FILTER_FEATURES = GROUP_FIELDS["features"] + ("exterior",)


def _object(value: object, field: str, allowed: tuple) -> dict:
    """Check that the value is a JSON object with the agreed keys."""
    if not isinstance(value, dict):
        raise ValueError(f"{field} must be a JSON object.")
    unexpected = set(value) - set(allowed)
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
    except ValueError as error:
        raise ValueError(f"{field} contains invalid Unicode.") from error
    return text


def _choice(value: object, field: str, choices: tuple) -> str:
    """Return the canonical spelling of a known value."""
    key = strip_accents_and_case(_text(value, field))
    for choice in choices:
        if strip_accents_and_case(choice) == key:
            return choice
    raise ValueError(f"Unknown {field} {value!r}. Expected one of {', '.join(choices)}.")


def _integer(
    value: object, field: str, minimum: int | None = None, maximum: int | None = None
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
        parsed = parse_date(text)
    except ValueError as error:
        raise ValueError(message) from error
    if parsed != text:
        raise ValueError(message)
    return text


def _url(value: object) -> str | None:
    """Check an optional web URL, allowing a bare domain with a path."""
    if value is None:
        return None
    text = _text(value, "url")
    # Match the scheme, host, optional port and path/query/fragment in order.
    match = re.fullmatch(
        r"(https?://)?(\[[0-9a-f:.]+\]|[^\s/:?#@\[\]]+)(:[0-9]*)?([/?#]\S*)?",
        text.lower(),
    )
    if not match:
        raise ValueError("url must be a web address.")
    scheme = match.group(1)
    host = match.group(2)
    port = match.group(3)
    if scheme is None and "://" in text:
        raise ValueError("url must use http:// or https://.")
    if scheme is None and "." not in host:
        raise ValueError("url must include a domain or start with http:// or https://.")
    if port and len(port) > 1 and not 1 <= int(port[1:]) <= 65535:
        raise ValueError("url must use a port between 1 and 65535.")
    return text


def clean_record(value: object) -> dict:
    """Validate a serialized listing and fill missing optional fields with null."""
    listing = _object(value, "listing", ROOT_FIELDS + tuple(GROUP_FIELDS) + SEASONAL_FIELDS)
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


def apply_changes(current: dict, changes: dict) -> dict:
    """Merge CLI fields without replacing untouched parts of a listing."""
    listing = {**current}
    for field in ROOT_FIELDS[1:] + SEASONAL_FIELDS:
        if field in changes:
            listing[field] = changes[field]
    for group, fields in GROUP_FIELDS.items():
        values = {**current.get(group, {})}
        for field in fields:
            if field in changes:
                values[field] = changes[field]
        listing[group] = values

    if "barrio" in changes and "district" not in changes:
        barrio = _text(changes["barrio"], "barrio")
        previous_barrio = current.get("location", {}).get("barrio", "")
        if strip_accents_and_case(barrio) != strip_accents_and_case(previous_barrio):
            if "district" in listing["location"]:
                del listing["location"]["district"]
    if changes.get("kind") == "long-term":
        for field in SEASONAL_FIELDS:
            if field not in changes and field in listing:
                del listing[field]
    return clean_record(listing)


def flatten_record(record: dict) -> dict:
    """Flatten the single-level field groups for filters and CSV columns."""
    flat = {field: record[field] for field in ROOT_FIELDS}
    for group in GROUP_FIELDS:
        flat.update(record[group])
    for field in SEASONAL_FIELDS:
        flat[field] = record.get(field)
    return flat


def _matches(
    flat: dict, text_filters: dict, exact_filters: dict, ranges: tuple, features: list[str]
) -> bool:
    """Check every requested filter against the flat fields of one listing."""
    for field, expected in text_filters.items():
        if strip_accents_and_case(flat[field]) != expected:
            return False
    for field, expected in exact_filters.items():
        if flat[field] != expected:
            return False
    for field, minimum, maximum in ranges:
        if minimum is not None and flat[field] < minimum:
            return False
        if maximum is not None and flat[field] > maximum:
            return False
    for field in features:
        if flat[field] is not True:
            return False
    return True


def select_records(listings: list[dict], filters: dict) -> list[dict]:
    """Apply all supplied filters and sort the matching listings."""
    if filters.get("district") is not None:
        normalize_district(filters["district"])
    if filters.get("property_type") is not None:
        _choice(filters["property_type"], "property type", PROPERTY_TYPES)
    text_filters = {
        field: strip_accents_and_case(_text(filters[field], field))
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
        if minimum is not None:
            _integer(minimum, f"minimum {field}", minimum=1 if field == "bathrooms" else 0)
        if maximum is not None:
            _integer(maximum, f"maximum {field}", minimum=0)
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError(f"Minimum {field} must be at most the maximum.")

    features = filters.get("with_features", [])
    selected = []
    for listing in listings:
        if _matches(flatten_record(listing), text_filters, exact_filters, ranges, features):
            selected.append(listing)
    # Begin with IDs so ties in any other sort also appear in ID order.
    selected = sorted(selected, key=lambda listing: listing["id"])
    order = filters.get("sort", "id")
    if order == "price":
        return sorted(selected, key=lambda listing: listing["price"])
    if order == "price_m2" and selected:
        max_size = max(listing["layout"]["size_m2"] for listing in selected)
        # Distinct price/size ratios differ by at least 1 / max_size².
        # A common scale keeps those ratios in order when using whole numbers.
        scale = max_size ** 2
        return sorted(
            selected, key=lambda listing: listing["price"] * scale // listing["layout"]["size_m2"]
        )
    if order == "size":
        return sorted(selected, key=lambda listing: listing["layout"]["size_m2"])
    if order == "newest":
        return sorted(selected, key=lambda listing: listing["date_seen"], reverse=True)
    return selected
