"""
Reads the command and calls the other modules.
"""

import argparse

from madrid_rent_tracker import commands, reports, storage

KINDS = ["long-term", "seasonal"]
STATUSES = ["seen", "contacted", "visited", "rejected"]
FEATURES = ["lift", "furnished", "air_conditioning", "terrace", "parking"]


def add_listing_options(parser: argparse.ArgumentParser, required: bool) -> None:
    """Options shared by add (the main ones are required) and update (all optional)."""
    parser.add_argument("--kind", choices=KINDS, required=required)
    parser.add_argument("--barrio", required=required)
    parser.add_argument("--price", required=required, help="Rent per month, for example 1250")
    parser.add_argument("--m2", dest="size_m2", type=int, required=required)
    parser.add_argument("--rooms", type=int, required=required)
    parser.add_argument("--baths", dest="bathrooms", type=int, required=required)
    parser.add_argument("--district", help="Optional: we find it from the barrio")
    parser.add_argument("--type", dest="property_type", help="piso, apartamento, estudio...")
    parser.add_argument("--floor", help="A number or bajo")
    parser.add_argument("--source")
    parser.add_argument("--url")
    parser.add_argument("--date-seen", help="YYYY-MM-DD or DD/MM/YYYY, today if empty")
    parser.add_argument("--status", choices=STATUSES)
    parser.add_argument("--min-months", type=int, help="Seasonal only")
    parser.add_argument("--bills-included", choices=["yes", "no"], help="Seasonal only")
    parser.add_argument("--exterior", choices=["yes", "no"])
    parser.add_argument("--lift", choices=["yes", "no"])
    parser.add_argument("--furnished", choices=["yes", "no"])
    parser.add_argument("--air-conditioning", choices=["yes", "no"])
    parser.add_argument("--terrace", choices=["yes", "no"])
    parser.add_argument("--parking", choices=["yes", "no"])


def add_filter_options(parser: argparse.ArgumentParser) -> None:
    """Filters of the list command."""
    parser.add_argument("--kind", choices=KINDS)
    parser.add_argument("--status", choices=STATUSES)
    parser.add_argument("--district")
    parser.add_argument("--barrio")
    parser.add_argument("--type")
    parser.add_argument("--min-price", type=int)
    parser.add_argument("--max-price", type=int)
    parser.add_argument("--min-m2", type=int)
    parser.add_argument("--rooms", type=int, help="Minimum number of rooms")
    parser.add_argument("--baths", type=int, help="Minimum number of bathrooms")
    parser.add_argument("--with", dest="features", nargs="+", choices=FEATURES)
    parser.add_argument("--sort", choices=["price", "price_m2"])


def build_parser() -> argparse.ArgumentParser:
    """Declare every command and its options."""
    parser = argparse.ArgumentParser(
        prog="madrid-rent-tracker",
        description="Track apartment listings in Madrid and compare districts",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add = subparsers.add_parser("add", help="Add a listing")
    add_listing_options(add, required=True)

    list_parser = subparsers.add_parser("list", help="List listings with filters")
    add_filter_options(list_parser)

    show = subparsers.add_parser("show", help="Show one listing")
    show.add_argument("id", type=int)

    update = subparsers.add_parser("update", help="Update a listing")
    update.add_argument("id", type=int)
    add_listing_options(update, required=False)

    delete = subparsers.add_parser("delete", help="Delete a listing")
    delete.add_argument("id", type=int)

    report = subparsers.add_parser("report", help="Run a report")
    reports.add_report_arguments(report)

    subparsers.add_parser("export", help="Export listings to CSV")
    subparsers.add_parser("backup", help="Make a timestamped backup")
    return parser


def main(argv=None) -> None:
    """Read the command, call the right function and print errors clearly."""
    args = build_parser().parse_args(argv)

    try:
        if args.command == "add":
            commands.add_listing(args)
        elif args.command == "list":
            commands.list_listings(args)
        elif args.command == "show":
            commands.show_listing(args)
        elif args.command == "update":
            commands.update_listing(args)
        elif args.command == "delete":
            commands.delete_listing(args)
        elif args.command == "report":
            listings = storage.load_listings()
            print(reports.run_report(args.name, listings.values(), args.max, args.kind, args.min_diff))
        elif args.command == "export":
            print(f"Exported to {storage.export_csv(storage.load_listings())}")
        elif args.command == "backup":
            print(f"Backup saved to {storage.backup()}")
    except (ValueError, OSError) as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    main()