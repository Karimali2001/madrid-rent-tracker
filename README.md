# Madrid Rent Tracker

A command-line tool that tracks apartment listings in Madrid and compares districts.

## Run the tracker

```bash
uv sync
uv run madrid-rent-tracker --help
```

These examples start with a fresh `data/demo-listings.json` and import the three synthetic records. The next listing has ID 4.

```bash
uv run madrid-rent-tracker --data-file data/demo-listings.json import-json data/records.json
uv run madrid-rent-tracker --data-file data/demo-listings.json list --district Tetuán --rooms 2 --with lift
uv run madrid-rent-tracker --data-file data/demo-listings.json add long-term --barrio Castillejos --price 1100 --m2 52 --rooms 2 --baths 1 --no-prompt
uv run madrid-rent-tracker --data-file data/demo-listings.json show 4
uv run madrid-rent-tracker --data-file data/demo-listings.json update 4 --status visited
uv run madrid-rent-tracker --data-file data/demo-listings.json export --output exports/demo-listings.csv
uv run madrid-rent-tracker --data-file data/demo-listings.json backup
uv run madrid-rent-tracker --data-file data/demo-listings.json delete 4
```

The tracker saves to `data/listings.json`. Put `--data-file PATH` before the subcommand to choose another store. CSV export defaults to `exports/listings.csv`, and backups go in the `backups` folder next to the store.

`add` prompts for optional fields. Use `--no-prompt` in scripts. If another edit is writing to the same file or has changed it since your command started, the tracker asks you to retry. A failed write can leave a `.failed` file beside the store or export for inspection.

Run the local checks from the repository root with `uv run python tests/test_cli.py`. Each check uses its own files under `tests/.runs`.

## Python I concepts used on this branch

| Where | Course material |
| --- | --- |
| `main.py` and `commands.py` use `argparse` subcommands, `main()`, and user input. | [Session 7](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-07-command-line-tools-and-automation), [Session 10](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-10-interactive-budget-manager) |
| `storage.py` uses JSON and `csv.DictWriter`, timestamped backup paths, and a temporary file followed by `os.replace()`. | [Session 5](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-05-file-io-and-structured-data), [Session 7](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-07-command-line-tools-and-automation), [Session 10](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-10-interactive-budget-manager) |
| `records.py` and `validators.py` use dictionaries, sets, `sorted()` with a key, text normalization, and regular expressions. | [Session 3](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-03-advanced-data-structures), [Session 4](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-04-python-idioms-and-patterns), [Session 6](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-06-advanced-string-and-data-cleaning) |
| `models.py` uses inheritance, `super()`, and class and static methods. | [Session 8](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-08-oop-foundations), [Session 9](https://github.com/ie-tech-university/programming-with-python-i/tree/main/session-09-advanced_oop-techniques) |
| `tests/test_cli.py` uses plain `assert` checks and the `if __name__ == "__main__"` guard. | [Session 6, Building Reusable Cleaning Modules](https://github.com/ie-tech-university/programming-with-python-i/blob/main/session-06-advanced-string-and-data-cleaning/session_6_concepts_guide.md#7-building-reusable-cleaning-modules) |

## AI assistance

OpenAI Codex helped draft the listing CLI and storage code, then audited and simplified the implementation and tests against the Python I materials through Session 18.
