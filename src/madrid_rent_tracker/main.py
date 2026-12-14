"""Parse the command line and hand off to the requested command."""

import argparse
import sys
from pathlib import Path

from . import commands, storage
from .records import FILTER_FEATURES, KINDS, STATUSES


def _nonnegative_integer(text: str) -> int:
    """Parse a whole number that can be zero."""
    try:
        value = int(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use a whole number.") from error
    if value < 0:
        raise argparse.ArgumentTypeError("Use zero or a positive whole number.")
    return value


def _positive_integer(text: str) -> int:
    """Parse a whole number greater than zero."""
    value = _nonnegative_integer(text)
    if value == 0:
        raise argparse.ArgumentTypeError("Use a positive whole number.")
    return value


def _parse_feature_filter(text: str) -> tuple[str, ...]:
    """Read comma-separated feature names."""
    features = tuple(part.strip().lower().replace("-", "_") for part in text.split(","))
    unknown = set(features) - set(FILTER_FEATURES)
    if unknown:
        raise argparse.ArgumentTypeError(f"Unknown feature(s) {', '.join(map(repr, sorted(unknown)))}.")
    return features


def _parse_floor_filter(text: str) -> int:
    """Handle named ground-floor searches or match an exact floor number."""
    value = text.strip().casefold()
    if value == "ground":
        return 0
    if value in ("top", "middle"):
        raise argparse.ArgumentTypeError(
            "This filter needs building height. Use ground or an exact floor number."
        )
    try:
        return int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("Use ground or an exact floor number.") from error


def _listing_options(parser: argparse.ArgumentParser, *, creating: bool = False) -> None:
    """Declare the shared editable fields for add and update."""
    parser.add_argument("--barrio", required=creating, default=argparse.SUPPRESS)
    parser.add_argument(
        "--district", default=argparse.SUPPRESS,
        help="Required when adding the first listing for a barrio",
    )
    parser.add_argument("--price", type=_positive_integer, required=creating, default=argparse.SUPPRESS)
    parser.add_argument(
        "--m2", dest="size_m2", type=_positive_integer, required=creating, default=argparse.SUPPRESS
    )
    parser.add_argument(
        "--rooms", type=_nonnegative_integer, required=creating, default=argparse.SUPPRESS
    )
    parser.add_argument(
        "--baths", dest="bathrooms", type=_positive_integer, required=creating, default=argparse.SUPPRESS
    )
    parser.add_argument("--type", dest="property_type", default=argparse.SUPPRESS)
    parser.add_argument("--source", default=argparse.SUPPRESS)
    parser.add_argument("--status", choices=STATUSES, default=argparse.SUPPRESS)
    parser.add_argument("--date-seen", metavar="YYYY-MM-DD", default=argparse.SUPPRESS)
    for field, (convert, hint) in commands.OPTIONAL_OPTIONS.items():
        parser.add_argument(
            f"--{field.replace('_', '-')}",
            type=convert,
            metavar=hint,
            default=argparse.SUPPRESS,
        )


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

    add = subparsers.add_parser("add", help="Add a listing")
    kind = add.add_mutually_exclusive_group(required=True)
    kind.add_argument("rental_kind", nargs="?", choices=KINDS)
    kind.add_argument("--kind", choices=KINDS, default=argparse.SUPPRESS)
    add.add_argument("--no-prompt", action="store_true", help="Skip interactive questions")
    _listing_options(add, creating=True)
    add.set_defaults(handler=commands.add_listing)

    import_json = subparsers.add_parser("import-json", help="Import listings from a JSON file")
    import_json.add_argument("source_file", type=Path)
    import_json.set_defaults(handler=commands.import_json)

    search = subparsers.add_parser("list", help="List listings with filters")
    search.add_argument("--district")
    search.add_argument("--barrio")
    search.add_argument("--min-price", type=_nonnegative_integer)
    search.add_argument("--max-price", type=_nonnegative_integer)
    search.add_argument("--min-m2", type=_nonnegative_integer)
    search.add_argument("--max-m2", type=_nonnegative_integer)
    search.add_argument("--type", dest="property_type")
    search.add_argument("--rooms", type=_nonnegative_integer, help="Minimum rooms, or 0 for studios")
    search.add_argument("--baths", dest="bathrooms", type=_positive_integer, help="Minimum bathrooms")
    search.add_argument("--kind", choices=KINDS)
    search.add_argument(
        "--with", dest="with_features", type=_parse_feature_filter, default=(),
        metavar="FEATURES", help=f"Comma-separated features ({', '.join(FILTER_FEATURES)})",
    )
    search.add_argument("--floor", type=_parse_floor_filter, help="Ground or an exact floor number")
    search.add_argument("--sort", choices=("id", "price", "price_m2", "size", "newest"), default="id")
    search.set_defaults(handler=commands.list_listings)

    show = subparsers.add_parser("show", help="Show one listing")
    show.add_argument("listing_id", type=_positive_integer)
    show.set_defaults(handler=commands.show_listing)

    update = subparsers.add_parser("update", help="Update a listing")
    update.add_argument("listing_id", type=_positive_integer)
    update.add_argument("--kind", choices=KINDS, default=argparse.SUPPRESS)
    _listing_options(update)
    update.set_defaults(handler=commands.update_listing)

    delete = subparsers.add_parser("delete", help="Delete a listing")
    delete.add_argument("listing_id", type=_positive_integer)
    delete.set_defaults(handler=commands.delete_listing)

    subparsers.add_parser("report", help="Run a report")

    export = subparsers.add_parser("export", help="Export listings to CSV")
    export.add_argument(
        "--output", type=Path, default=storage.EXPORT_FILE,
        help=f"CSV output path (default {storage.EXPORT_FILE})",
    )
    export.set_defaults(handler=commands.export_listings)

    backup = subparsers.add_parser("backup", help="Make a timestamped backup")
    backup.set_defaults(handler=commands.backup_listings)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run a command and convert input or file errors to terminal messages."""
    args = build_parser().parse_args(argv)
    if args.command == "report":
        print("report is not implemented yet.")
        return 0
    try:
        args.handler(args)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("Cancelled.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
