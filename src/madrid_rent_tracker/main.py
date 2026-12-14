"""
Reads the command and calls the other modules.
"""

import argparse



from madrid_rent_tracker import reports, storage

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="madrid-rent-tracker", description="Track apartment listings in Madrid and compare districts")
    
    subparsers = parser.add_subparsers(dest="command", required=True)
    add = subparsers.add_parser("add", help="Add a listing")
    add.add_argument("--kind", choices=["long-term", "seasonal"], required=True)
    
    subparsers.add_parser("import-json", help="Import listings from a json file")
    subparsers.add_parser("list", help="List listings with filters")
    subparsers.add_parser("show", help="Show one listing")
    subparsers.add_parser("update", help="Update a listing")
    subparsers.add_parser("delete", help="Delete a listing")
    report = subparsers.add_parser("report", help="Run a report")
    reports.add_report_arguments(report)
    subparsers.add_parser("export", help="Export listings to CSV")
    subparsers.add_parser("backup", help="Make a timestamped backup")
    
    
    return parser

    


def main(argv=None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    
    
    try: 
        if args.command == "report":
            listings = storage.load_listings()
            print(reports.run_report(args.name, listings.values(), args.max, args.kind, args.min_diff))
        else:
            print(f"{args.command} is not a valid command")
            
    except ValueError as error:
        print(f"Error: {error}")

if __name__ == "__main__":
    main()
