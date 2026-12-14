"""Exercise the installed command with an isolated data file."""

import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
COMMAND = Path(sys.executable).with_name(
    "madrid-rent-tracker.exe" if os.name == "nt" else "madrid-rent-tracker"
)


class TrackerTests(unittest.TestCase):
    """Run each command as a separate process to verify persistence."""

    def setUp(self) -> None:
        """Create a fresh file path for each test."""
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.data = self.root / "data" / "listings.json"

    def run_cli(self, *args: str, ok: bool = True) -> subprocess.CompletedProcess[str]:
        """Run the actual console script or check an expected failure."""
        result = subprocess.run(
            [COMMAND, "--data-file", self.data, *args],
            cwd=self.root,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=os.environ | {"PYTHONIOENCODING": "utf-8"},
            timeout=10,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout)
            self.assertNotIn("Traceback", result.stderr)
        return result

    def add_example(self, *options: str, kind: str = "seasonal") -> None:
        """Add a synthetic listing through the documented flags."""
        self.run_cli(
            "add", kind, "--district", "chamartin", "--barrio", "Ciudad Jardín",
            "--price", "1250", "--m2", "55", "--rooms", "1", "--baths", "1", *options,
        )

    def test_missing_data_is_empty(self) -> None:
        """List is readable when the tracker has never been used."""
        self.assertIn("No listings", self.run_cli("list").stdout)
        self.assertFalse(self.data.exists())

    def test_bad_store_is_preserved(self) -> None:
        """Malformed JSON and invalid record shapes block writes."""
        self.data.parent.mkdir()
        for contents in (b"{broken", b"[]\xff", b"{}", b'[{"id": 1}]'):
            with self.subTest(contents=contents):
                self.data.write_bytes(contents)
                result = self.run_cli("delete", "1", ok=False)
                self.assertIn("corrupt", result.stderr.lower())
                self.assertEqual(self.data.read_bytes(), contents)

    def test_add_and_show_survive_restart(self) -> None:
        """Add saves the agreed nested shape and show returns it."""
        self.add_example("--lift", "yes", "--bills-included", "no", "--min-months", "2")
        listing = json.loads(self.run_cli("show", "1").stdout)
        self.assertEqual(listing, json.loads(self.data.read_text(encoding="utf-8"))[0])
        self.assertEqual(
            listing["location"], {"district": "Chamartín", "barrio": "Ciudad Jardín"}
        )
        self.assertEqual(listing["kind"], "seasonal")
        self.assertEqual(listing["layout"]["size_m2"], 55)
        self.assertIs(listing["features"]["lift"], True)
        self.assertIs(listing["bills_included"], False)
        self.assertEqual(listing["min_months"], 2)

    def test_existing_kind_flag_works(self) -> None:
        """Keep the original skeleton's add syntax."""
        self.run_cli(
            "add", "--kind", "long-term", "--district", "Tetuán", "--barrio",
            "Bellas Vistas", "--price", "950", "--m2", "50", "--rooms", "2", "--baths", "1",
        )
        self.assertEqual(json.loads(self.run_cli("show", "1").stdout)["kind"], "long-term")

    def test_filter_combines_features_ranges_and_location(self) -> None:
        """Combine options and match district and barrio without accents."""
        self.run_cli("import-json", str(ROOT / "data" / "records.json"))
        matched = self.run_cli(
            "list", "--district", "  TETUAN  ", "--barrio", "bellas vistas",
            "--rooms", "2", "--min-price", "950", "--max-price", "950",
            "--min-m2", "50", "--max-m2", "50", "--with", "lift",
            "--kind", "long-term", "--floor", "3",
        ).stdout
        self.assertIn("#2", matched)
        self.assertNotIn("#1", matched)
        self.assertNotIn("#3", matched)

        match = self.run_cli("list", "--floor", "ground", "--with", "lift,exterior").stdout
        self.assertIn("#1", match)
        self.assertNotIn("#2", match)
        ordered = self.run_cli("list", "--sort", "price").stdout
        self.assertLess(ordered.index("#2"), ordered.index("#1"))

    def test_invalid_filters_report_actionable_errors(self) -> None:
        """Reject reversed ranges, unknown features and unknown top floors."""
        cases = (
            (("--min-price", "200", "--max-price", "100"), "price"),
            (("--with", "lift,microwave"), "microwave"),
            (("--floor", "top"), "building"),
            (("--type", "hotel"), "property type"),
        )
        for flags, message in cases:
            with self.subTest(flags=flags):
                result = self.run_cli("list", *flags, ok=False)
                self.assertIn(message, result.stderr)

    def test_update_and_delete_preserve_other_fields(self) -> None:
        """A partial change, including False and zero, saves across runs."""
        self.add_example("--lift", "yes", "--min-months", "2")
        self.run_cli("update", "1", "--status", "visited", "--rooms", "0", "--lift", "no")
        updated = json.loads(self.run_cli("show", "1").stdout)
        self.assertEqual(updated["status"], "visited")
        self.assertEqual(updated["layout"]["rooms"], 0)
        self.assertEqual(updated["layout"]["size_m2"], 55)
        self.assertIs(updated["features"]["lift"], False)
        self.assertEqual(updated["min_months"], 2)

        self.run_cli("update", "1", "--kind", "long-term")
        changed_kind = json.loads(self.run_cli("show", "1").stdout)
        self.assertEqual(changed_kind["kind"], "long-term")
        self.assertNotIn("min_months", changed_kind)
        self.run_cli("delete", "1")
        self.assertEqual(json.loads(self.data.read_text(encoding="utf-8")), [])
        self.assertIn("1", self.run_cli("show", "1", ok=False).stderr)

    def test_invalid_changes_leave_store_intact(self) -> None:
        """Bad field values and unknown IDs leave the original bytes intact."""
        self.add_example()
        before = self.data.read_bytes()
        for args in (
            ("update", "1", "--price", "-2"),
            ("update", "1", "--date-seen", "2026-02-29"),
            ("update", "1", "--district", "Madrid"),
            ("update", "1", "--source", " "),
            ("update", "1", "--url", "https://example.com:bad"),
            ("update", "1", "--lift", "perhaps"),
            ("update", "1", "--min-months", "12"),
            ("update", "1"),
            ("update", "99", "--status", "visited"),
            ("delete", "99"),
        ):
            with self.subTest(args=args):
                self.assertTrue(self.run_cli(*args, ok=False).stderr.strip())
                self.assertEqual(self.data.read_bytes(), before)

    def test_import_uses_agreed_schema_and_reports_skips(self) -> None:
        """Keep valid rows, skip invalid or repeated IDs, and preserve the source."""
        source = self.root / "import.json"
        sample = json.loads((ROOT / "data" / "records.json").read_text(encoding="utf-8"))
        sample.extend([
            dict(sample[0]),
            dict(sample[0], id=7, price=True),
            dict(sample[1], id=8, contact="synthetic-placeholder"),
            "wrong row type",
            dict(sample[2], id=9, source="\ud800"),
        ])
        source.write_text(json.dumps(sample), encoding="utf-8")
        before = source.read_bytes()
        imported = self.run_cli("import-json", str(source))
        self.assertIn("Imported 3", imported.stdout)
        self.assertIn("skipped 5", imported.stdout)
        for row in (4, 5, 6, 7, 8):
            self.assertIn(f"Row {row}", imported.stderr)
        self.assertIn("duplicate", imported.stderr.lower())
        self.assertEqual(source.read_bytes(), before)
        self.assertIn("Imported 0", self.run_cli("import-json", str(source)).stdout)
        self.assertEqual(len(json.loads(self.data.read_text(encoding="utf-8"))), 3)

    def test_can_infer_district_from_the_team_map_without_existing_listings(self) -> None:
        self.run_cli(
            "add", "seasonal", "--barrio", "ciudad jardin", "--price", "1200",
            "--m2", "50", "--rooms", "1", "--baths", "1",
        )
        listing = json.loads(self.run_cli("show", "1").stdout)
        self.assertEqual(
            listing["location"], {"district": "Chamartín", "barrio": "Ciudad Jardín"}
        )

    def test_updating_barrio_pairs_it_with_its_district(self) -> None:
        self.run_cli("import-json", str(ROOT / "data" / "records.json"))
        self.run_cli("update", "1", "--barrio", "bellas vistas")
        listing = json.loads(self.run_cli("show", "1").stdout)
        self.assertEqual(
            listing["location"], {"district": "Tetuán", "barrio": "Bellas Vistas"}
        )
        self.run_cli("update", "1", "--barrio", "Castillejos")
        listing = json.loads(self.run_cli("show", "1").stdout)
        self.assertEqual(
            listing["location"], {"district": "Tetuán", "barrio": "Castillejos"}
        )
        before = self.data.read_bytes()
        result = self.run_cli("update", "1", "--district", "Retiro", ok=False)
        self.assertIn("does not belong", result.stderr)
        self.assertEqual(self.data.read_bytes(), before)

    def test_unreadable_import_is_an_error(self) -> None:
        """A bad input file never creates or replaces the store."""
        source = self.root / "import.json"
        self.run_cli("import-json", str(source), ok=False)
        source.write_text("invalid", encoding="utf-8")
        self.run_cli("import-json", str(source), ok=False)
        self.assertFalse(self.data.exists())

    def test_csv_is_flat_and_keeps_accents_and_quoting(self) -> None:
        """Export both rental kinds with a stable header and optional values."""
        self.run_cli("import-json", str(ROOT / "data" / "records.json"))
        self.run_cli("update", "1", "--source", 'Class example, "A"')
        output = self.root / "exports" / "rent.csv"
        self.run_cli("export", "--output", str(output))
        with output.open(encoding="utf-8", newline="") as file:
            reader = csv.DictReader(file)
            rows = list(reader)
            self.assertEqual(len(reader.fieldnames or []), 22)
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[0]["barrio"], "Ciudad Jardín")
        self.assertEqual(rows[0]["source"], 'Class example, "A"')
        self.assertEqual(rows[0]["min_months"], "1")
        self.assertEqual(rows[1]["min_months"], "")

        before = self.data.read_bytes()
        lock_file = self.data.with_name(f"{self.data.name}.lock")
        self.run_cli("export", "--output", str(self.data), ok=False)
        self.run_cli("export", "--output", str(lock_file), ok=False)
        self.assertEqual(self.data.read_bytes(), before)
        self.assertEqual(lock_file.read_bytes(), b"")

    def test_timestamped_backups_are_exact_and_distinct(self) -> None:
        """Two backups keep the original bytes and get unique names."""
        self.assertIn("Nothing to back up", self.run_cli("backup", ok=False).stderr)
        self.add_example()
        before = self.data.read_bytes()
        self.run_cli("backup")
        self.run_cli("backup")
        backups = sorted((self.data.parent / "backups").glob("listings_*.json"))
        self.assertEqual(len(backups), 2)
        for backup in backups:
            self.assertRegex(backup.stem, r"^listings_\d{8}_\d{6}_\d{6}$")
            self.assertEqual(backup.read_bytes(), before)

    def test_concurrent_adds_get_distinct_ids(self) -> None:
        """Writers serialize the read, edit and save sequence."""
        with ThreadPoolExecutor(max_workers=4) as executor:
            jobs = [executor.submit(self.add_example) for _ in range(8)]
            for job in jobs:
                job.result()
        saved = json.loads(self.data.read_text(encoding="utf-8"))
        self.assertEqual(sorted(row["id"] for row in saved), list(range(1, 9)))


if __name__ == "__main__":
    unittest.main()
