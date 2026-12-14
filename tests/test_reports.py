"""Tests for the four reports in reports.py.

Run them with:  uv run python -m unittest discover -s tests
"""

import unittest

from madrid_rent_tracker import reports
from madrid_rent_tracker.models import BILLS_PER_M2


def make_record(listing_id, district, barrio, price, size_m2, lift, furnished, exterior,
                kind="long-term", bills_included=None):
    """A small, valid listing dictionary in the team's record format.

    Terrace, parking and air conditioning are left unknown (None).
    """
    record = {
        "id": listing_id,
        "kind": kind,
        "source": "manual",
        "url": None,
        "date_seen": "2026-12-10",
        "status": "seen",
        "price": price,
        "location": {"barrio": barrio, "district": district},
        "layout": {
            "property_type": "piso",
            "size_m2": size_m2,
            "rooms": 2,
            "bathrooms": 1,
            "floor": 2,
            "exterior": exterior,
        },
        "features": {
            "lift": lift,
            "furnished": furnished,
            "air_conditioning": None,
            "terrace": None,
            "parking": None,
        },
    }
    if kind == "seasonal":
        record["bills_included"] = bills_included
        record["min_months"] = 3
    return record


# Real monthly cost = price + size * BILLS_PER_M2 (2 €/m²), unless bills are included.
SAMPLE = [
    # Usera: cheap
    make_record(1, "Usera", "Almendrales", 700, 50, True, False, True),   # 800 -> 16.0
    make_record(2, "Usera", "Moscardó", 760, 55, False, False, False),    # 870 -> 15.8
    make_record(3, "Usera", "Zofío", 900, 50, True, True, True),          # 1000 -> 20.0
    # Tetuán: middle
    make_record(4, "Tetuán", "Bellas Vistas", 950, 50, True, False, False),  # 1050 -> 21.0
    make_record(5, "Tetuán", "Cuatro Caminos", 1000, 50, True, True, True),  # 1100 -> 22.0
    # Chamberí: expensive, one seasonal with bills included
    make_record(6, "Chamberí", "Trafalgar", 1300, 50, True, True, True),     # 1400 -> 28.0
    make_record(7, "Chamberí", "Arapiles", 1150, 50, True, True, True,
                kind="seasonal", bills_included=True),       # 1150 -> 23.0
    make_record(8, "Chamberí", "Gaztambide", 1500, 50, False, True, False),  # 1600 -> 32.0
    # Salamanca: only one listing
    make_record(9, "Salamanca", "Guindalera", 1400, 70, True, True, True),  # 1540 -> 22.0
]


class HelperTests(unittest.TestCase):

    def test_seasonal_with_bills_included_costs_only_the_rent(self):
        seasonal, long_term = reports.to_listings([SAMPLE[6], SAMPLE[5]])
        self.assertEqual(seasonal.comparable_cost(), 1150)
        self.assertEqual(long_term.comparable_cost(), 1300 + 50 * BILLS_PER_M2)

    def test_real_price_per_m2_includes_bills(self):
        listing = reports.to_listings([SAMPLE[0]])[0]
        self.assertEqual(reports.real_price_per_m2(listing), 16.0)

    def test_ascii_bar_is_proportional(self):
        self.assertEqual(reports.ascii_bar(15, 30, width=10), "█████")
        self.assertEqual(reports.ascii_bar(30, 30, width=10), "█" * 10)
        self.assertEqual(reports.ascii_bar(5, 0), "")


class RankingTests(unittest.TestCase):

    def test_districts_sorted_cheapest_first_with_medians(self):
        rows = reports.report_rows("ranking", SAMPLE)
        self.assertEqual([row["district"] for row in rows],
                         ["Usera", "Tetuán", "Salamanca", "Chamberí"])
        self.assertEqual(rows[0]["median_eur_m2"], 16.0)
        self.assertEqual(rows[0]["listings"], 3)
        self.assertEqual(rows[1]["median_eur_m2"], 21.5)
        self.assertEqual([row["rank"] for row in rows], [1, 2, 3, 4])

    def test_text_has_a_bar_for_every_district(self):
        text = reports.run_report("ranking", SAMPLE)
        self.assertIn("Usera", text)
        bars = [line for line in text.splitlines() if "█" in line]
        self.assertEqual(len(bars), 4)
        # The most expensive district gets the longest bar.
        self.assertTrue(bars[-1].endswith("█" * reports.BAR_WIDTH))


class BudgetTests(unittest.TestCase):

    def test_counts_listings_that_fit_per_district(self):
        rows = reports.report_rows("budget", SAMPLE, max_cost=1100)
        by_district = {row["district"]: row for row in rows}
        self.assertEqual(by_district["Usera"]["fit"], 3)
        self.assertEqual(by_district["Tetuán"]["fit"], 2)
        self.assertEqual(by_district["Chamberí"]["fit"], 0)
        self.assertEqual(by_district["Chamberí"]["cheapest"], 1150)
        self.assertEqual(rows[0]["district"], "Usera")

    def test_kind_filter(self):
        rows = reports.report_rows("budget", SAMPLE, max_cost=1200, kind="seasonal")
        self.assertEqual(rows, [{"district": "Chamberí", "fit": 1, "listings": 1, "cheapest": 1150}])

    def test_text_output(self):
        text = reports.run_report("budget", SAMPLE, max_cost=1100, kind="long-term")
        self.assertIn("Long-term rentals at or under €1,100 a month with bills:", text)
        self.assertIn("3 of 3 listings fit", text)

    def test_bad_budget_gives_a_clear_error(self):
        for bad in (None, 0, -500, "cheap"):
            with self.assertRaises(ValueError):
                reports.report_rows("budget", SAMPLE, max_cost=bad)
        with self.assertRaises(ValueError):
            reports.report_rows("budget", SAMPLE, max_cost=1000, kind="weekly")


class DealsTests(unittest.TestCase):

    def test_finds_listings_far_from_their_district_median(self):
        rows = reports.report_rows("deals", SAMPLE)
        found = {row["id"]: row["difference_pct"] for row in rows}
        # Usera median 16.0: #3 at 20.0 is 25% above.
        self.assertEqual(found[3], 25)
        # Chamberí median 28.0: #7 (bills included) at 23.0 is 18% below.
        self.assertEqual(found[7], -18)
        self.assertNotIn(1, found)      # exactly the median
        self.assertNotIn(9, found)      # only listing in Salamanca
        self.assertEqual(rows[0]["id"], 7)   # best deal first

    def test_text_output(self):
        text = reports.run_report("deals", SAMPLE)
        self.assertIn("#7", text)
        self.assertIn("18% below the district median", text)
        self.assertIn("25% above the district median", text)

    def test_higher_threshold_shows_fewer_listings(self):
        self.assertLess(len(reports.report_rows("deals", SAMPLE, min_diff=20)),
                        len(reports.report_rows("deals", SAMPLE)))
        with self.assertRaises(ValueError):
            reports.report_rows("deals", SAMPLE, min_diff=-1)


class FeaturesTests(unittest.TestCase):

    def test_with_and_without_medians(self):
        rows = {row["feature"]: row for row in reports.report_rows("features", SAMPLE)}
        furnished = rows["Furnished"]
        # Furnished: 20, 22, 28, 23, 32, 22 -> 22.5. Not furnished: 16, 15.8, 21 -> 16.0
        self.assertEqual(furnished["with"], 22.5)
        self.assertEqual(furnished["without"], 16.0)
        self.assertEqual(furnished["difference_pct"], 41)

    def test_unknown_values_are_skipped(self):
        rows = {row["feature"]: row for row in reports.report_rows("features", SAMPLE)}
        # Nobody filled in terrace or parking.
        self.assertIsNone(rows["Terrace"]["difference_pct"])
        self.assertIn("not enough data", reports.run_report("features", SAMPLE))


class EmptyAndBadInputTests(unittest.TestCase):

    def test_no_listings_never_crashes(self):
        for name in ("ranking", "deals", "features"):
            self.assertEqual(reports.run_report(name, []), reports.NO_DATA)
        self.assertEqual(reports.run_report("budget", [], max_cost=1000), reports.NO_DATA)

    def test_unknown_report_name(self):
        with self.assertRaises(ValueError):
            reports.run_report("cheapest", SAMPLE)


if __name__ == "__main__":
    unittest.main()
