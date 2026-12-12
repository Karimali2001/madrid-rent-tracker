"""Clean and check every input: districts, barrios, prices."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from typing import Any, Optional

from madrid_rent_tracker.zones import DISTRICTS, DISTRICT_BARRIOS

VALID_KINDS: set[str] = {"long-term", "seasonal"}
VALID_STATUSES: set[str] = {"seen", "contacted", "visited", "rejected"}
VALID_PROPERTY_TYPES: set[str] = {
    "piso", "apartamento", "ático", "dúplex", "estudio", "casa o chalet"
}

_SPANISH_NUMBERS: dict[str, int] = {
    "un": 1, "uno": 1, "una": 1,
    "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12,
}


def strip_accents_and_case(text: str) -> str:
    """Normalise string"""
    if not isinstance(text, str):
        raise ValueError("Expected text string.")
    cleaned = " ".join(text.strip().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return no_accents.lower()


_DISTRICT_LOOKUP: dict[str, str] = {
    strip_accents_and_case(d): d for d in DISTRICTS
}

_BARRIO_LOOKUP: dict[str, list[tuple[str, str]]] = {}
for _dist, _barrios in DISTRICT_BARRIOS.items():
    for _b in _barrios:
        _BARRIO_LOOKUP.setdefault(strip_accents_and_case(_b), []).append((_b, _dist))

_PROPERTY_TYPE_LOOKUP: dict[str, str] = {
    strip_accents_and_case(pt): pt for pt in VALID_PROPERTY_TYPES
}


def normalize_district(raw: Any) -> str:
    """Validate and return canonical district name"""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("District cannot be empty.")
    key = strip_accents_and_case(raw)
    if key not in _DISTRICT_LOOKUP:
        raise ValueError(f"Unknown Madrid district: '{raw}'.")
    return _DISTRICT_LOOKUP[key]


def normalize_location(barrio_raw: Any, district_raw: Any = None) -> dict[str, str]:
    """Validate barrio and optional district"""
    if not isinstance(barrio_raw, str) or not barrio_raw.strip():
        raise ValueError("Barrio cannot be empty.")
    b_key = strip_accents_and_case(barrio_raw)
    if b_key not in _BARRIO_LOOKUP:
        raise ValueError(f"Unknown Madrid barrio: '{barrio_raw}'.")

    matches = _BARRIO_LOOKUP[b_key]
    if district_raw is not None and str(district_raw).strip() != "":
        canonical_dist = normalize_district(district_raw)
        for canonical_barrio, dist in matches:
            if dist == canonical_dist:
                return {"barrio": canonical_barrio, "district": canonical_dist}
        raise ValueError(
            f"Barrio '{matches[0][0]}' does not belong to district '{canonical_dist}'."
        )

    canonical_barrio, inferred_dist = matches[0]
    return {"barrio": canonical_barrio, "district": inferred_dist}


def parse_price(raw: Any) -> int:
    if isinstance(raw, bool):
        raise ValueError("Price cannot be a boolean.")
    if isinstance(raw, (int, float)):
        val = int(round(raw))
        if val <= 0:
            raise ValueError("Price must be a positive integer.")
        return val
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Price cannot be empty.")

    text = raw.strip()
    if re.search(r"(^|\s)-\s*\d", text):
        raise ValueError("Price cannot be negative.")

    # Match European thousands-dot format (1.250) or plain digits (1250), ignoring decimals after comma
    match = re.search(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,\d+)?", text)
    if not match:
        raise ValueError(f"Could not parse price from '{raw}'.")
    digits = match.group(1).replace(".", "")
    val = int(digits)
    if val <= 0:
        raise ValueError("Price must be greater than zero.")
    return val


def parse_size_m2(raw: Any) -> int:
    """Parse property size in square metres"""
    if isinstance(raw, bool):
        raise ValueError("Size cannot be a boolean.")
    if isinstance(raw, (int, float)):
        val = int(round(raw))
        if val <= 0:
            raise ValueError("Size in m² must be positive.")
        return val
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Size cannot be empty.")

    if re.search(r"(^|\s)-\s*\d", raw):
        raise ValueError("Size in m² cannot be negative.")
    match = re.search(r"(\d+)", raw)
    if not match:
        raise ValueError(f"Could not parse size from '{raw}'.")
    val = int(match.group(1))
    if val <= 0:
        raise ValueError("Size in m² must be positive.")
    return val


def parse_non_negative_int(raw: Any, field_name: str = "value") -> int:
    """Parse rooms, bathrooms, or counts >= 0"""
    if isinstance(raw, bool):
        raise ValueError(f"{field_name} cannot be a boolean.")
    if isinstance(raw, int):
        if raw < 0:
            raise ValueError(f"{field_name} cannot be negative.")
        return raw
    if isinstance(raw, str) and raw.strip():
        if re.search(r"(^|\s)-\s*\d", raw):
            raise ValueError(f"{field_name} cannot be negative.")
        match = re.search(r"(\d+)", raw)
        if match:
            return int(match.group(1))
    raise ValueError(f"Invalid {field_name}: '{raw}'.")


def parse_floor(raw: Any) -> Optional[int]:
    """Parse Spanish Idealista floor strings into integer level."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError("Floor cannot be a boolean.")
    if isinstance(raw, int):
        if raw < -3 or raw > 60:
            raise ValueError(f"Unrealistic floor number: {raw}.")
        return raw
    if not isinstance(raw, str):
        raise ValueError(f"Invalid floor value: '{raw}'.")

    cleaned = strip_accents_and_case(raw)
    if not cleaned or cleaned in {"none", "null", "n/a", "-"}:
        return None
    if any(word in cleaned for word in ("bajo", "baja", "entresuelo", "ground")):
        return 0
    if "sotano" in cleaned:
        m_sub = re.search(r"-?\d+", cleaned)
        return -int(m_sub.group(0)) if m_sub else -1

    match = re.search(r"(-?\d+)", cleaned)
    if not match:
        raise ValueError(f"Could not parse floor from '{raw}'.")
    floor_num = int(match.group(1))
    if floor_num < -3 or floor_num > 60:
        raise ValueError(f"Unrealistic floor number: {floor_num}.")
    return floor_num


def parse_min_months(raw: Any) -> Optional[int]:
    """Extract minimum stay in months from int or Spanish seasonal text.
    """
    if raw is None:
        return None
    if isinstance(raw, bool):
        raise ValueError("Minimum months cannot be a boolean.")
    if isinstance(raw, int):
        if raw < 1 or raw > 36:
            raise ValueError("Minimum months must be between 1 and 36.")
        return raw
    if not isinstance(raw, str):
        raise ValueError(f"Invalid min_months value: '{raw}'.")

    cleaned = strip_accents_and_case(raw)
    if not cleaned or cleaned in {"none", "null", "n/a", "-"}:
        return None

    # Range pattern like "1 a 11 meses" or "de 3 a 9 meses"
    range_match = re.search(r"\b(\d{1,2})\s*(?:a|-|hasta)\s*\d{1,2}\s*mes", cleaned)
    if range_match:
        val = int(range_match.group(1))
        if 1 <= val <= 36:
            return val

    # Explicit minimum pattern with digits: "minimo 6 meses", "estancia minima de 3 meses"
    min_digit = re.search(
        r"(?:minim[oa]|estancia\s+minim[oa])(?:\s+de)?\s+(\d{1,2})\s*mes", cleaned
    )
    if min_digit:
        val = int(min_digit.group(1))
        if 1 <= val <= 36:
            return val

    # Word numbers: "estancia minima de nueve meses"
    min_word = re.search(
        r"(?:minim[oa]|estancia\s+minim[oa])(?:\s+de)?\s+([a-z]+)\s*mes", cleaned
    )
    if min_word and min_word.group(1) in _SPANISH_NUMBERS:
        return _SPANISH_NUMBERS[min_word.group(1)]

    # Fallback plain number + meses ("6 meses")
    plain_match = re.search(r"\b(\d{1,2})\s*mes(?:es)?\b", cleaned)
    if plain_match:
        val = int(plain_match.group(1))
        if 1 <= val <= 36:
            return val

    raise ValueError(f"Could not parse minimum stay months from '{raw}'.")


def parse_date(raw: Any) -> str:
    """Validate and normalise a date into ISO format."""
    if isinstance(raw, datetime):
        return raw.date().isoformat()
    if isinstance(raw, date):
        return raw.isoformat()
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Date cannot be empty.")

    text = raw.strip()
    # ISO YYYY-MM-DD or YYYY/MM/DD
    iso_match = re.fullmatch(r"(\d{4})[-/](\d{2})[-/](\d{2})", text)
    if iso_match:
        y, m, d = map(int, iso_match.groups())
        return date(y, m, d).isoformat()

    # European DD/MM/YYYY or DD-MM-YYYY
    eu_match = re.fullmatch(r"(\d{2})[-/](\d{2})[-/](\d{4})", text)
    if eu_match:
        d, m, y = map(int, eu_match.groups())
        return date(y, m, d).isoformat()

    raise ValueError(f"Invalid date format '{raw}'. Expected YYYY-MM-DD or DD/MM/YYYY.")


def parse_bool(raw: Any, allow_none: bool = True) -> Optional[bool]:
    """Parse boolean or English/Spanish yes/no inputs."""
    if raw is None:
        if allow_none:
            return None
        raise ValueError("Boolean value cannot be None.")
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str):
        cleaned = strip_accents_and_case(raw)
        if cleaned == "" and allow_none:
            return None
        if cleaned in {"true", "yes", "y", "si", "1", "con", "amueblado", "exterior"}:
            return True
        if cleaned in {"false", "no", "n", "0", "sin", "interior"}:
            return False
    raise ValueError(f"Invalid yes/no value: '{raw}'.")


def normalize_kind(raw: Any) -> str:
    """Validate rental kind"""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Rental kind cannot be empty.")
    cleaned = strip_accents_and_case(raw)
    if cleaned in {"long-term", "long term", "longterm", "larga estancia", "habitual"}:
        return "long-term"
    if cleaned in {"seasonal", "temporada", "alquiler de temporada"}:
        return "seasonal"
    raise ValueError(f"Invalid rental kind '{raw}'. Expected 'long-term' or 'seasonal'.")


def normalize_status(raw: Any) -> str:
    """Validate listing tracking status."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Status cannot be empty.")
    cleaned = strip_accents_and_case(raw)
    if cleaned not in VALID_STATUSES:
        raise ValueError(f"Invalid status '{raw}'. Must be one of {sorted(VALID_STATUSES)}.")
    return cleaned


def normalize_property_type(raw: Any) -> str:
    """Validate Idealista property type."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Property type cannot be empty.")
    cleaned = strip_accents_and_case(raw)
    if cleaned not in _PROPERTY_TYPE_LOOKUP:
        raise ValueError(
            f"Invalid property type '{raw}'. Must be one of {sorted(VALID_PROPERTY_TYPES)}."
        )
    return _PROPERTY_TYPE_LOOKUP[cleaned]


def validate_listing_dict(raw: dict[str, Any]) -> dict[str, Any]:
    """Validate and clean a full listing dictionary"""
    if not isinstance(raw, dict):
        raise ValueError("Listing record must be a JSON object.")

    kind = normalize_kind(raw.get("kind"))
    source = str(raw.get("source") or "idealista").strip()
    if not source:
        raise ValueError("Source cannot be empty.")

    url_raw = raw.get("url")
    url = str(url_raw).strip() if url_raw not in (None, "") else None

    date_seen = parse_date(raw.get("date_seen", date.today().isoformat()))
    status = normalize_status(raw.get("status", "seen"))
    price = parse_price(raw.get("price"))

    loc_raw = raw.get("location")
    if not isinstance(loc_raw, dict):
        raise ValueError("Missing or invalid 'location' object.")
    location = normalize_location(loc_raw.get("barrio"), loc_raw.get("district"))

    layout_raw = raw.get("layout")
    if not isinstance(layout_raw, dict):
        raise ValueError("Missing or invalid 'layout' object.")
    layout = {
        "property_type": normalize_property_type(layout_raw.get("property_type")),
        "size_m2": parse_size_m2(layout_raw.get("size_m2")),
        "rooms": parse_non_negative_int(layout_raw.get("rooms"), "rooms"),
        "bathrooms": parse_non_negative_int(layout_raw.get("bathrooms"), "bathrooms"),
        "floor": parse_floor(layout_raw.get("floor")),
        "exterior": parse_bool(layout_raw.get("exterior"), allow_none=True),
    }
    if layout["bathrooms"] < 1:
        raise ValueError("Bathrooms must be at least 1.")

    feat_raw = raw.get("features") or {}
    if not isinstance(feat_raw, dict):
        raise ValueError("Invalid 'features' object.")
    features = {
        "lift": parse_bool(feat_raw.get("lift"), allow_none=True),
        "furnished": parse_bool(feat_raw.get("furnished"), allow_none=True),
        "air_conditioning": parse_bool(feat_raw.get("air_conditioning"), allow_none=True),
        "terrace": parse_bool(feat_raw.get("terrace"), allow_none=True),
        "parking": parse_bool(feat_raw.get("parking"), allow_none=True),
    }

    cleaned: dict[str, Any] = {
        "kind": kind,
        "source": source,
        "url": url,
        "date_seen": date_seen,
        "status": status,
        "price": price,
        "location": location,
        "layout": layout,
        "features": features,
    }

    if "id" in raw and raw["id"] is not None:
        lid = parse_non_negative_int(raw["id"], "id")
        if lid < 1:
            raise ValueError("Listing ID must be >= 1.")
        cleaned["id"] = lid

    if kind == "seasonal":
        cleaned["bills_included"] = parse_bool(raw.get("bills_included"), allow_none=True)
        cleaned["min_months"] = parse_min_months(raw.get("min_months"))

    return cleaned