"""Parse the command line and hand off to the requested command."""

import argparse
import sys
from pathlib import Path

from . import commands, storage
from .records import FILTER_FEATURES, KINDS, STATUSES


def _listing_options(parser: argparse.ArgumentParser) -> None:
    """Declare the shared editable fields for add and update."""
    parser.add_argument("--barrio")
    parser.add_argument("--district", help="Madrid district, inferred when the barrio is known")
    parser.add_argument("--price", type=int)
    parser.add_argument("--m2", dest="size_m2", type=int)
    parser.add_argument("--rooms", type=int)
    parser.add_argument("--baths", dest="bathrooms", type=int)
    parser.add_argument("--type", dest="property_type")
    parser.add_argument("--source")
    parser.add_argument("--status", help="Listing status (seen, contacted, visited or rejected)")
    parser.add_argument("--date-seen", help="Date first seen (YYYY-MM-DD)")
    for field, hint in commands.OPTIONAL_OPTIONS.items():
        parser.add_argument(f"--{field.replace('_', '-')}", help=f"{hint} or unknown")


def build_parser() -> argparse.ArgumentParser:
    """Create the tracker CLI and its subcommands."""
    parser = argparse.ArgumentParser(
        description="Track apartment listings in Madrid and compare districts."
    )
    parser.add_argument(
        "--data-file", type=Path, default=storage.DATA_FILE,
        help=f"JSON store to use (default {storage.DATA_FILE})",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    add = subparsers.add_parser(
        "add", help="Add a listing",
        description="Add a long-term or seasonal listing. Put the kind after add or use --kind.",
    )
    add.add_argument("--kind", help="long-term or seasonal")
    add.add_argument("--no-prompt", action="store_true", help="Skip interactive questions")
    _listing_options(add)

    import_json = subparsers.add_parser("import-json", help="Import listings from a JSON file")
    import_json.add_argument("source_file", type=Path)

    search = subparsers.add_parser("list", help="List listings with filters")
    search.add_argument("--district")
    search.add_argument("--barrio")
    search.add_argument("--min-price", type=int)
    search.add_argument("--max-price", type=int)
    search.add_argument("--min-m2", type=int)
    search.add_argument("--max-m2", type=int)
    search.add_argument("--type", dest="property_type")
    search.add_argument("--rooms", type=int, help="Minimum rooms, or 0 for studios")
    search.add_argument("--baths", dest="bathrooms", type=int, help="Minimum bathrooms")
    search.add_argument("--kind", help="long-term or seasonal")
    search.add_argument(
        "--with", dest="with_features",
        help=f"Comma-separated features ({', '.join(FILTER_FEATURES)})",
    )
    search.add_argument("--floor", help="Ground or an exact floor number")
    search.add_argument("--sort", default="id", help="id, price, price_m2, size or newest")

    show = subparsers.add_parser("show", help="Show one listing")
    show.add_argument("listing_id", type=int)

    update = subparsers.add_parser("update", help="Update a listing")
    update.add_argument("listing_id", type=int)
    update.add_argument("--kind", help="long-term or seasonal")
    _listing_options(update)

    delete = subparsers.add_parser("delete", help="Delete a listing")
    delete.add_argument("listing_id", type=int)

    subparsers.add_parser("report", help="Run a report")

    export = subparsers.add_parser("export", help="Export listings to CSV")
    export.add_argument(
        "--output", type=Path, default=storage.EXPORT_FILE,
        help=f"CSV output path (default {storage.EXPORT_FILE})",
    )

    subparsers.add_parser("backup", help="Make a timestamped backup")
    return parser


def _add_arguments(argv: list[str], parser: argparse.ArgumentParser) -> list[str]:
    """Read `add KIND` as `add --kind KIND` before parsing the options."""
    if not argv:
        return argv
    command = 0
    option = argv[0].split("=")[0]
    if option == "--data-file":
        command = 1 if "=" in argv[0] else 2
    kind_index = command + 1
    if len(argv) <= kind_index or argv[command] != "add" or argv[kind_index][:1] == "-":
        return argv
    for argument in argv[kind_index + 1:]:
        if argument.split("=")[0] == "--kind":
            parser.error("Provide the rental kind only once.")
    return argv[:kind_index] + ["--kind"] + argv[kind_index:]


def _check_options(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """Use ordinary conditions to check command-specific options."""
    if args.command == "add":
        if args.kind is None:
            parser.error("Provide a rental kind as the first argument to add or with --kind.")
        required = {
            "--barrio": args.barrio, "--price": args.price, "--m2": args.size_m2,
            "--rooms": args.rooms, "--baths": args.bathrooms,
        }
        missing = [flag for flag, value in required.items() if value is None]
        if missing:
            parser.error(f"add requires {', '.join(missing)}.")
    if args.command in ("add", "list", "update"):
        if args.kind is not None and args.kind not in KINDS:
            parser.error("Use long-term or seasonal for the rental kind.")
    if args.command in ("add", "update"):
        if args.status is not None and args.status not in STATUSES:
            parser.error("Use seen, contacted, visited or rejected for the status.")
    if args.command == "list" and args.sort not in ("id", "price", "price_m2", "size", "newest"):
        parser.error("Sort by id, price, price_m2, size or newest.")


def main(argv: list[str] | None = None) -> int:
    """Run a command and convert input or file errors to terminal messages."""
    parser = build_parser()
    arguments = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(_add_arguments(arguments, parser))
    _check_options(args, parser)

    try:
        if args.command == "add":
            commands.add_listing(args)
        elif args.command == "import-json":
            commands.import_json(args)
        elif args.command == "list":
            commands.list_listings(args)
        elif args.command == "show":
            commands.show_listing(args)
        elif args.command == "update":
            commands.update_listing(args)
        elif args.command == "delete":
            commands.delete_listing(args)
        elif args.command == "export":
            commands.export_listings(args)
        elif args.command == "backup":
            commands.backup_listings(args)
        elif args.command == "report":
            print("report is not implemented yet.")
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
