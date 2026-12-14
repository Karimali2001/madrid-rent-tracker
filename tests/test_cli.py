"""Check the listing commands with plain assertions and separate sample files."""

import csv
import json
import os
import re
from datetime import datetime
from pathlib import Path

from madrid_rent_tracker import storage
from madrid_rent_tracker.main import main
from madrid_rent_tracker.models import Listing
from madrid_rent_tracker.records import select_records


SAMPLE = Path("data/records.json")


def run(data: Path, arguments: list[str], status: int = 0) -> None:
    """Check the result of a command using this test's store."""
    assert main(["--data-file", str(data)] + arguments) == status


def add_example(data: Path, options: list[str] | None = None) -> None:
    """Create a seasonal listing with the usual command-line arguments."""
    arguments = [
        "add", "seasonal", "--barrio", "Ciudad Jardín", "--price", "1250",
        "--m2", "55", "--rooms", "1", "--baths", "1", "--no-prompt",
    ]
    run(data, arguments + (options or []))


def read_bytes(path: Path) -> bytes:
    """Read the exact bytes of a store, an export, or a backup."""
    with open(path, "rb") as file:
        return file.read()


def check_empty_store(data: Path) -> None:
    """Listing an empty store does not create one."""
    run(data, ["list"])
    assert not data.exists()


def check_corrupt_store(data: Path) -> None:
    """A bad store stays intact when an edit fails."""
    corrupt_examples = (b"{broken", b"[]\xff", b"{}", b'[{"id": 1}]', b"[" * 1000 + b"]" * 1000)
    for contents in corrupt_examples:
        with open(data, "wb") as file:
            file.write(contents)
        run(data, ["delete", "1"], status=1)
        assert read_bytes(data) == contents


def check_add_and_show(data: Path) -> None:
    """Save the nested listing and show it on a later invocation."""
    add_example(data, ["--lift", "yes", "--bills-included", "no", "--min-months", "2"])
    run(data, ["show", "1"])
    listing = storage.load_listings(data)[1]
    assert listing["location"] == {"district": "Chamartín", "barrio": "Ciudad Jardín"}
    assert listing["kind"] == "seasonal"
    assert listing["layout"]["size_m2"] == 55
    assert listing["features"]["lift"] is True
    assert listing["bills_included"] is False
    assert listing["min_months"] == 2


def check_named_kind(data: Path) -> None:
    """Keep the original named form of the rental-kind argument."""
    run(data, [
        "add", "--kind", "long-term", "--district", "Tetuán", "--barrio", "Bellas Vistas",
        "--price", "950", "--m2", "50", "--rooms", "2", "--baths", "1", "--no-prompt",
    ])
    assert storage.load_listings(data)[1]["kind"] == "long-term"


def check_filters(data: Path) -> None:
    """Combine location, price, layout, and feature filters and check the ordering."""
    run(data, ["import-json", str(SAMPLE)])
    rows = list(storage.load_listings(data).values())
    filters = {
        "district": "  TETUAN  ", "barrio": "bellas vistas", "rooms": 2,
        "min_price": 950, "max_price": 950, "min_m2": 50, "max_m2": 50,
        "with_features": ["lift"], "kind": "long-term", "floor": 3,
    }
    assert [row["id"] for row in select_records(rows, filters)] == [2]
    ground = select_records(rows, {"floor": 0, "with_features": ["lift", "exterior"]})
    assert [row["id"] for row in ground] == [1]
    ordered = select_records(rows, {"sort": "price"})
    assert [row["price"] for row in ordered] == sorted(row["price"] for row in rows)
    run(data, ["list", "--floor", "ground", "--with", "lift,exterior", "--sort", "price_m2"])


def check_invalid_filters(data: Path) -> None:
    """Invalid ranges or unknown features produce an error status."""
    for flags in (
        ["--min-price", "200", "--max-price", "100"],
        ["--with", "lift,microwave"],
        ["--floor", "top"],
        ["--type", "hotel"],
    ):
        run(data, ["list"] + flags, status=1)


def check_update_and_delete(data: Path) -> None:
    """Apply zero and false values, then switch rental kind and delete the listing."""
    add_example(data, ["--lift", "yes", "--min-months", "2"])
    run(data, ["update", "1", "--status", "visited", "--rooms", "0", "--lift", "no"])
    updated = storage.load_listings(data)[1]
    assert updated["status"] == "visited"
    assert updated["layout"]["rooms"] == 0
    assert updated["layout"]["size_m2"] == 55
    assert updated["features"]["lift"] is False
    assert updated["min_months"] == 2

    run(data, ["update", "1", "--lift", "unknown"])
    assert storage.load_listings(data)[1]["features"]["lift"] is None
    run(data, ["update", "1", "--kind", "long-term"])
    assert "min_months" not in storage.load_listings(data)[1]
    run(data, ["delete", "1"])
    assert storage.load_listings(data) == {}
    run(data, ["show", "1"], status=1)


def check_invalid_changes(data: Path) -> None:
    """Rejected changes preserve the original bytes."""
    add_example(data)
    before = read_bytes(data)
    for args in (
        ["update", "1", "--price", "-2"],
        ["update", "1", "--date-seen", "2026-02-29"],
        ["update", "1", "--district", "Madrid"],
        ["update", "1", "--source", " "],
        ["update", "1", "--url", "https://example.com:bad"],
        ["update", "1", "--url", "ftp.example://example.com"],
        ["update", "1", "--lift", "perhaps"],
        ["update", "1", "--min-months", "12"],
        ["update", "1"],
        ["update", "99", "--status", "visited"],
        ["delete", "99"],
    ):
        run(data, args, status=1)
        assert read_bytes(data) == before


def check_import(data: Path) -> None:
    """Keep valid rows, skip invalid or repeated IDs, and preserve the source."""
    folder = Path(os.path.dirname(data))
    source = folder / "import.json"
    with open(SAMPLE, encoding="utf-8") as file:
        sample = json.load(file)
    sample.extend([
        sample[0],
        {**sample[0], "id": 7, "price": True},
        {**sample[1], "id": 8, "contact": "synthetic-placeholder"},
        "wrong row type",
        {**sample[2], "id": 9, "source": "\ud800"},
    ])
    with open(source, "w", encoding="utf-8") as file:
        json.dump(sample, file)
    original = read_bytes(source)
    assert storage.import_listings(source, data)[0] == 3
    assert storage.import_listings(source, data)[0] == 0
    assert read_bytes(source) == original
    assert sorted(storage.load_listings(data)) == [1, 2, 3]


def check_barrio_update(data: Path) -> None:
    """Infer the new district and reject a conflicting pair."""
    add_example(data, ["--district", "chamarti\u0301n"])
    assert storage.load_listings(data)[1]["location"]["district"] == "Chamartín"
    run(data, ["update", "1", "--barrio", "bellas vistas"])
    assert storage.load_listings(data)[1]["location"] == {
        "district": "Tetuán", "barrio": "Bellas Vistas",
    }
    run(data, ["update", "1", "--barrio", "Castillejos"])
    assert storage.load_listings(data)[1]["location"] == {
        "district": "Tetuán", "barrio": "Castillejos",
    }
    before = read_bytes(data)
    run(data, ["update", "1", "--district", "Retiro"], status=1)
    assert read_bytes(data) == before


def check_unreadable_import(data: Path) -> None:
    """Missing and malformed input files cannot create a store."""
    source = Path(os.path.dirname(data)) / "import.json"
    run(data, ["import-json", str(source)], status=1)
    source.write_text("invalid", encoding="utf-8")
    run(data, ["import-json", str(source)], status=1)
    assert not data.exists()


def check_csv_export(data: Path) -> None:
    """CSV keeps all the columns, Spanish accents, quotes and empty cells."""
    run(data, ["import-json", str(SAMPLE)])
    run(data, ["update", "1", "--source", 'Class example, "A"'])
    output = Path(os.path.dirname(data)) / "exports" / "rent.csv"
    run(data, ["export", "--output", str(output)])
    run(data, ["export", "--output", str(output)])
    with open(output, encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 3
    assert len(rows[0]) == 22
    assert rows[0]["barrio"] == "Ciudad Jardín"
    assert rows[0]["source"] == 'Class example, "A"'
    assert rows[0]["min_months"] == "1"
    assert rows[1]["min_months"] == ""

    before = read_bytes(data)
    draft = Path(f"{data}.tmp")
    run(data, ["export", "--output", str(data)], status=1)
    run(data, ["export", "--output", str(draft)], status=1)
    assert read_bytes(data) == before
    assert not draft.exists()


def check_timestamped_backup(data: Path) -> None:
    """Both backups have their own names and are exact copies."""
    run(data, ["backup"], status=1)
    add_example(data)
    before = read_bytes(data)
    run(data, ["backup"])
    run(data, ["backup"])
    folder = Path(os.path.dirname(data)) / "backups"
    backups = list(folder.iterdir())
    assert len(backups) == 2
    for backup in backups:
        assert re.fullmatch(r"listings_\d{8}_\d{6}_\d{6}\.json", backup.name)
        assert read_bytes(backup) == before


def check_pending_edit(data: Path) -> None:
    """A second writer leaves the first writer's draft and store intact."""
    add_example(data)
    before = read_bytes(data)
    draft = Path(f"{data}.tmp")
    draft.write_text("write in progress", encoding="utf-8")
    run(data, ["update", "1", "--status", "visited"], status=1)
    assert read_bytes(data) == before
    with open(draft, encoding="utf-8") as file:
        assert file.read() == "write in progress"
    os.replace(draft, f"{draft}.finished")
    run(data, ["update", "1", "--status", "visited"])
    assert storage.load_listings(data)[1]["status"] == "visited"


def check_stale_edit(data: Path) -> None:
    """A command cannot overwrite a change saved since it loaded the store."""
    add_example(data)
    original = storage.load_listings(data)
    run(data, ["update", "1", "--status", "visited"])
    try:
        storage.save_listings({}, data, previous=original)
    except ValueError as error:
        assert "listings changed" in str(error).lower()
    else:
        raise AssertionError("An outdated copy was accepted")
    assert storage.load_listings(data)[1]["status"] == "visited"
    assert not Path(f"{data}.tmp").exists()


def check_model_round_trip(data: Path) -> None:
    """Load both listing types using the class method and their overrides."""
    run(data, ["import-json", str(SAMPLE)])
    for row in storage.load_listings(data).values():
        listing = Listing.from_dict(row)
        assert listing.to_dict() == row
        assert "real cost" in listing.describe()


def run_checks() -> None:
    """Run each check in a new folder under tests/.runs."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    work = Path("tests") / ".runs" / stamp
    checks = [
        check_empty_store, check_corrupt_store, check_add_and_show, check_named_kind,
        check_filters, check_invalid_filters, check_update_and_delete, check_invalid_changes,
        check_import, check_barrio_update, check_unreadable_import, check_csv_export,
        check_timestamped_backup, check_pending_edit, check_stale_edit, check_model_round_trip,
    ]
    for number, check in enumerate(checks, start=1):
        folder = work / str(number)
        os.makedirs(folder)
        check(folder / "listings.json")
    print(f"Passed all {len(checks)} checks.")


if __name__ == "__main__":
    run_checks()
