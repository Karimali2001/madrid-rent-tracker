"""District ranking, budget, good deals, feature value.

Every report works in two steps:
1. a ``*_rows`` function computes the numbers and returns a list of dictionaries
   (easy to test, and ready for csv.DictWriter when exporting a report);
2. a ``format_*`` function turns those rows into text for the terminal.

All prices are *real* monthly costs: each listing is turned into a
LongTermRental or SeasonalRental object, and its comparable_cost() method adds
the estimated bills when they are not included (polymorphism).
"""

import argparse
import statistics

from madrid_rent_tracker.models import Listing

REPORT_NAMES = ("ranking", "budget", "deals", "features")
KINDS = ("long-term", "seasonal")

# Feature name in the record -> label shown in the report.
FEATURE_LABELS = {
    "furnished": "Furnished",
    "terrace": "Terrace",
    "lift": "Lift",
    "air_conditioning": "Air conditioning",
    "exterior": "Exterior",
    "parking": "Parking",
}

BAR_CHAR = "█"
BAR_WIDTH = 30          # length of the longest bar in the ranking chart
DEFAULT_MIN_DIFF = 10   # deals report: show listings at least 10% off the median

NO_DATA = "No listings to report on yet. Add or import some listings first."


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def to_listings(records: list[dict]) -> list[Listing]:
    """Turn the saved dictionaries into LongTermRental / SeasonalRental objects."""
    return [Listing.from_dict(record) for record in records]


def real_price_per_m2(listing: Listing) -> float:
    """Real monthly cost (rent plus bills) divided by the size of the flat."""
    return round(listing.comparable_cost() / listing.layout["size_m2"], 1)


def group_by_district(listings: list[Listing]) -> dict[str, list[Listing]]:
    """Put the listings of each district together: {district: [listings]}."""
    groups: dict[str, list[Listing]] = {}
    for listing in listings:
        district = listing.location["district"]
        groups.setdefault(district, []).append(listing)
    return groups


def feature_value(listing: Listing, name: str) -> bool | None:
    """True, False or None (unknown) for a feature. 'exterior' lives in layout."""
    if name == "exterior":
        return listing.layout.get("exterior")
    return listing.features.get(name)


def percent_difference(value: float, reference: float) -> int:
    """How many percent value is above (+) or below (-) the reference."""
    return round((value - reference) / reference * 100)


def ascii_bar(value: float, largest: float, width: int = BAR_WIDTH) -> str:
    """A bar of █ characters whose length is proportional to the value."""
    if largest <= 0:
        return ""
    return BAR_CHAR * max(1, round(value / largest * width))


def euros(amount: int) -> str:
    """1150 -> '€1,150'."""
    return f"€{amount:,}"


# ---------------------------------------------------------------------------
# 1. District ranking
# ---------------------------------------------------------------------------

def ranking_rows(listings: list[Listing]) -> list[dict]:
    """Median real €/m² per district, cheapest district first."""
    groups = group_by_district(listings)
    rows = [
        {
            "district": district,
            "listings": len(group),
            "median_eur_m2": round(statistics.median(real_price_per_m2(x) for x in group), 1),
        }
        for district, group in groups.items()
    ]
    rows = sorted(rows, key=lambda row: (row["median_eur_m2"], row["district"]))
    for position, row in enumerate(rows, start=1):
        row["rank"] = position
    return rows


def format_ranking(rows: list[dict]) -> str:
    """Ranking table with one ASCII bar per district."""
    if not rows:
        return NO_DATA
    largest = max(row["median_eur_m2"] for row in rows)
    lines = [f"{'#':>2}  {'District':<22}{'Listings':>8}  {'Median €/m²':>11}"]
    for row in rows:
        bar = ascii_bar(row["median_eur_m2"], largest)
        lines.append(
            f"{row['rank']:>2}  {row['district']:<22}{row['listings']:>8}  "
            f"{row['median_eur_m2']:>11.1f}  {bar}"
        )
    lines.append("€/m² uses the real monthly cost: rent plus estimated bills.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 2. Where can I afford?
# ---------------------------------------------------------------------------

def check_budget_options(max_cost: int | None, kind: str | None) -> None:
    """Clear errors instead of crashes for a bad budget or rental kind."""
    if max_cost is None:
        raise ValueError("The budget report needs a budget, for example: report budget --max 1100")
    if isinstance(max_cost, bool) or not isinstance(max_cost, int) or max_cost <= 0:
        raise ValueError("The budget must be a positive whole number of euros.")
    if kind is not None and kind not in KINDS:
        raise ValueError(f"Unknown rental kind '{kind}'. Use long-term or seasonal.")


def budget_rows(listings: list[Listing], max_cost: int, kind: str | None = None) -> list[dict]:
    """For each district: how many listings fit the budget, and the cheapest one."""
    check_budget_options(max_cost, kind)
    if kind is not None:
        listings = [listing for listing in listings if listing.kind == kind]

    rows = []
    for district, group in group_by_district(listings).items():
        costs = [listing.comparable_cost() for listing in group]
        rows.append({
            "district": district,
            "fit": len([cost for cost in costs if cost <= max_cost]),
            "listings": len(costs),
            "cheapest": min(costs),
        })
    # Cheapest district first, so the ones that fit the budget come on top.
    return sorted(rows, key=lambda row: (row["cheapest"], row["district"]))


def format_budget(rows: list[dict], max_cost: int, kind: str | None = None) -> str:
    """One line per district: how many listings fit and the cheapest one."""
    what = {"long-term": "Long-term rentals", "seasonal": "Seasonal rentals"}.get(kind, "Rentals")
    if not rows:
        return f"No {what.lower()} saved yet." if kind else NO_DATA
    lines = [f"{what} at or under {euros(max_cost)} a month with bills:"]
    for row in rows:
        fit = f"{row['fit']} of {row['listings']} listing{'s' if row['listings'] != 1 else ''} fit"
        lines.append(f"{row['district']:<22}{fit:<22}cheapest {euros(row['cheapest'])}")
    total_fit = sum(row["fit"] for row in rows)
    lines.append(f"{total_fit} listing(s) fit your budget in total.")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 3. Good deal finder
# ---------------------------------------------------------------------------

def deals_rows(listings: list[Listing], min_diff: int = DEFAULT_MIN_DIFF) -> list[dict]:
    """Listings whose real €/m² is at least min_diff % away from their district median.

    A district needs 2 or more listings, otherwise there is nothing to compare with.
    Best deals (furthest below the median) come first.
    """
    if min_diff < 0:
        raise ValueError("The minimum difference cannot be negative.")
    rows = []
    for district, group in group_by_district(listings).items():
        if len(group) < 2:
            continue
        median = statistics.median(real_price_per_m2(x) for x in group)
        for listing in group:
            difference = percent_difference(real_price_per_m2(listing), median)
            if difference <= -min_diff or difference >= min_diff:
                rows.append({
                    "id": listing.id,
                    "kind": listing.kind,
                    "district": district,
                    "real_cost": listing.comparable_cost(),
                    "eur_m2": real_price_per_m2(listing),
                    "district_median_eur_m2": round(median, 1),
                    "difference_pct": difference,
                })
    return sorted(rows, key=lambda row: (row["difference_pct"], row["id"]))


def format_deals(rows: list[dict], min_diff: int = DEFAULT_MIN_DIFF) -> str:
    """One line per listing that is far from its district median."""
    if not rows:
        return (
            f"No listing is {min_diff}% or more away from its district median "
            "(a district needs at least 2 listings to compare)."
        )
    lines = []
    for row in rows:
        label = f"{row['kind'].capitalize()} in {row['district']}"
        difference = row["difference_pct"]
        if difference < 0:
            comparison = f"{-difference}% below the district median"
        else:
            comparison = f"{difference}% above the district median"
        lines.append(f"#{row['id']:<4}{label:<34}{euros(row['real_cost']):>8}  {comparison}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 4. What a feature is worth
# ---------------------------------------------------------------------------

def features_rows(listings: list[Listing]) -> list[dict]:
    """Median real €/m² with and without each feature. Unknown values are skipped."""
    rows = []
    for name, label in FEATURE_LABELS.items():
        with_it = [real_price_per_m2(x) for x in listings if feature_value(x, name) is True]
        without = [real_price_per_m2(x) for x in listings if feature_value(x, name) is False]
        row = {"feature": label, "with": None, "without": None, "difference_pct": None}
        if with_it and without:
            row["with"] = round(statistics.median(with_it), 1)
            row["without"] = round(statistics.median(without), 1)
            row["difference_pct"] = percent_difference(row["with"], row["without"])
        rows.append(row)
    # Biggest premium first; features without enough data go last.
    known = [row for row in rows if row["difference_pct"] is not None]
    unknown = [row for row in rows if row["difference_pct"] is None]
    known = sorted(known, key=lambda row: row["difference_pct"], reverse=True)
    return known + unknown


def format_features(rows: list[dict]) -> str:
    """Table of medians with and without each feature."""
    known = [row for row in rows if row["difference_pct"] is not None]
    if not known:
        return "Not enough listings yet: each feature needs listings with it and without it."
    lines = [f"{'Feature':<18}{'With':>6}{'Without':>10}{'Difference':>13}"]
    for row in rows:
        if row["difference_pct"] is None:
            lines.append(f"{row['feature']:<18}{'not enough data':>29}")
        else:
            sign = "+" if row["difference_pct"] > 0 else ""
            change = f"{sign}{row['difference_pct']}%"
            lines.append(
                f"{row['feature']:<18}{row['with']:>6.1f}{row['without']:>10.1f}{change:>13}"
            )
    lines.append("Values are median real €/m² (rent plus estimated bills).")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Used by main.py
# ---------------------------------------------------------------------------

def add_report_arguments(parser: argparse.ArgumentParser) -> None:
    """Options of the 'report' subcommand. In main.py:

        report = subparsers.add_parser("report", help="Run a report")
        reports.add_report_arguments(report)
        ...
        if args.command == "report":
            listings = storage.load_listings(args.data_file)
            print(reports.run_report(args.name, listings.values(), args.max, args.kind, args.min_diff))
    """
    parser.add_argument("name", choices=REPORT_NAMES, help="Which report to run")
    parser.add_argument("--max", type=int, help="Budget report: maximum real monthly cost in euros")
    parser.add_argument("--kind", choices=KINDS, help="Budget report: only this kind of rental")
    parser.add_argument("--min-diff", type=int, default=DEFAULT_MIN_DIFF,
                        help="Deals report: minimum difference from the median, in percent")


def report_rows(name: str, records: list[dict], max_cost: int | None = None,
                kind: str | None = None, min_diff: int = DEFAULT_MIN_DIFF) -> list[dict]:
    """Rows of any report, e.g. to export them to CSV with csv.DictWriter."""
    listings = to_listings(records)
    if name == "ranking":
        return ranking_rows(listings)
    if name == "budget":
        return budget_rows(listings, max_cost, kind)
    if name == "deals":
        return deals_rows(listings, min_diff)
    if name == "features":
        return features_rows(listings)
    raise ValueError(f"Unknown report '{name}'. Choose one of: {', '.join(REPORT_NAMES)}.")


def run_report(name: str, records: list[dict], max_cost: int | None = None,
               kind: str | None = None, min_diff: int = DEFAULT_MIN_DIFF) -> str:
    """Compute a report from the saved records and return the text to print."""
    records = list(records)
    rows = report_rows(name, records, max_cost, kind, min_diff)
    if not records:
        return NO_DATA
    if name == "ranking":
        return format_ranking(rows)
    if name == "budget":
        return format_budget(rows, max_cost, kind)
    if name == "deals":
        return format_deals(rows, min_diff)
    return format_features(rows)
