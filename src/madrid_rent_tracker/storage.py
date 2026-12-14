"""Load and save records.json, CSV export, backups."""

import json 
from pathlib import Path

from madrid_rent_tracker.validators import validate_listing_dict

DATA_FILE = Path("data/records.json")


def load_listings() -> dict[int, dict]:
    """
    Read the JSON file and return the listings by ID
    """
    
    if not DATA_FILE.exists():
        return {}

    try:
        
        with open(DATA_FILE, encoding="utf-8") as file:
            rows = json.load(file)
    except json.JSONDecodeError: 
        raise ValueError(f"{DATA_FILE} is broken. Restore a copy from data/backups")

    listings = {}
    
    for row in rows:
        record = validate_listing_dict(row)
        
        listings[record["id"]] = record 
        
    return listings        