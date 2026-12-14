# Madrid Rent Tracker

A command-line tool for students and young professionals moving to Madrid. You save every listing you find while flat-hunting, with the same details idealista shows, and the tool ranks Madrid's districts by **real monthly cost** (rent plus bills), so you can see in one command where you can afford to live.

Python I group project, IE University.

## Install

You need Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run madrid-rent-tracker --help
```

The tool uses only the Python standard library.

### Start from the sample data

`data/sample.json` holds 30+ made-up listings across Madrid's districts, so every report has something to show:

```bash
uv run madrid-rent-tracker import-json data/sample.json
uv run madrid-rent-tracker report ranking
```

## Commands

Listings are saved in `data/listings.json`. Every command accepts `--data-file PATH` to use another file.

| Command | What it does | Example |
|---|---|---|
| `add` | Add a listing. Core fields as flags, then short questions for the optional ones (Enter to skip, `--no-prompt` to skip them all) | `uv run madrid-rent-tracker add seasonal --barrio "Ciudad Jardín" --price 1250 --m2 55 --rooms 1 --baths 1` |
| `import-json` | Load many listings from a JSON file; invalid rows are skipped with the reason | `uv run madrid-rent-tracker import-json data/sample.json` |
| `list` | List and filter listings, like idealista's search | `uv run madrid-rent-tracker list --district Tetuán --rooms 2 --with lift --max-price 1300` |
| `show` | Show every field of one listing | `uv run madrid-rent-tracker show 1` |
| `update` | Change any field, for example the status | `uv run madrid-rent-tracker update 1 --status visited` |
| `delete` | Remove a listing by ID | `uv run madrid-rent-tracker delete 1` |
| `report` | Run one of the four reports below | `uv run madrid-rent-tracker report ranking` |
| `export` | Write all listings to a CSV file (default `exports/listings.csv`) | `uv run madrid-rent-tracker export` |
| `backup` | Timestamped copy of the data file in `data/backups/` | `uv run madrid-rent-tracker backup` |

### Filters for `list`

| Filter | Flag |
|---|---|
| District, barrio | `--district Tetuán`, `--barrio Guindalera` |
| Price (€/month) | `--min-price 900 --max-price 1300` |
| Size (m²) | `--min-m2 50 --max-m2 80` |
| Property type | `--type piso` (piso, apartamento, ático, dúplex, estudio, casa o chalet) |
| Rooms, bathrooms (at least) | `--rooms 2` (`--rooms 0` = studios only), `--baths 2` |
| Rental type | `--kind long-term` or `--kind seasonal` |
| Features | `--with lift,furnished,terrace` (also `air_conditioning`, `parking`, `exterior`) |
| Floor | `--floor ground` or an exact number, e.g. `--floor 3` |
| Sort | `--sort price`, `price_m2`, `size`, `newest` or `id` |

District and barrio names can be typed without accents or capitals: `chamberi` becomes **Chamberí**.

## Reports

Every report uses the **real monthly cost** of each listing. A long-term rental never includes bills, so the tool adds an estimate (€2 per m² a month). A seasonal rental costs just its rent when bills are included. Without this, a seasonal flat with bills would look more expensive than it really is.

**1. District ranking:** median real €/m² per district, cheapest first.

```
$ uv run madrid-rent-tracker report ranking
 #  District              Listings  Median €/m²
 1  Usera                        3         16.0  █████████████████
 2  Tetuán                       2         21.5  ███████████████████████
 3  Salamanca                    1         22.0  ████████████████████████
 4  Chamberí                     3         28.0  ██████████████████████████████
```

**2. Where can I afford?** How many listings in each district fit a budget, with bills.

```
$ uv run madrid-rent-tracker report budget --max 1100 --kind long-term
Long-term rentals at or under €1,100 a month with bills:
Usera                 3 of 3 listings fit   cheapest €800
Tetuán                2 of 2 listings fit   cheapest €1,050
Chamberí              0 of 2 listings fit   cheapest €1,400
```

**3. Good deal finder:** listings at least 10% below or above their district's median €/m² (change it with `--min-diff 15`). A district needs at least 2 listings.

```
$ uv run madrid-rent-tracker report deals
#7   Seasonal in Chamberí                €1,150  18% below the district median
#3   Long-term in Usera                  €1,000  25% above the district median
```

**4. What a feature is worth:** median real €/m² of listings with and without each feature. Listings where the feature is unknown are left out.

```
$ uv run madrid-rent-tracker report features
Feature             With   Without   Difference
Furnished           22.5      16.0         +41%
Exterior            22.0      21.0          +5%
```

*(Outputs from the test data in `tests/test_reports.py`.)*

## How it's built

```
src/madrid_rent_tracker/
├── main.py        argparse: reads the command and calls the other modules
├── validators.py  cleans and checks every input (districts, barrios, prices, floors, dates)
├── zones.py       Madrid's 21 districts and 131 barrios
├── models.py      Listing → LongTermRental, SeasonalRental
├── reports.py     ranking, budget, deals, features
└── storage.py     JSON load and save, CSV export, backups
```

One listing is one nested dictionary:

```json
{
  "id": 1, "kind": "seasonal", "source": "idealista", "url": null,
  "date_seen": "2026-12-04", "status": "seen", "price": 1250,
  "location": {"barrio": "Ciudad Jardín", "district": "Chamartín"},
  "layout": {"property_type": "piso", "size_m2": 55, "rooms": 1, "bathrooms": 1, "floor": 0, "exterior": true},
  "features": {"lift": true, "furnished": true, "air_conditioning": true, "terrace": false, "parking": false},
  "bills_included": true, "min_months": 1
}
```

## Course requirements

| Session | Requirement | Where it is |
|---|---|---|
| I | uv project, `src/` layout, type hints and docstrings | `pyproject.toml`, `uv.lock`, `src/madrid_rent_tracker/`; every function has type hints and a docstring |
| II | Never crash on bad input | `validators.py` raises a clear `ValueError` for unknown districts, negative prices, bad dates…; `main.py` prints the message instead of a traceback; `reports.check_budget_options()` |
| III | dict, set, nested structures | `zones.DISTRICT_BARRIOS` (dict of district → set of barrios), `zones.DISTRICTS` (set), listings stored as a dict by ID, each one a nested dict |
| IV | Comprehensions, `sorted` with lambda, `enumerate` | `reports.ranking_rows()`, `reports.features_rows()`, `reports.deals_rows()` |
| V | JSON store, CSV export | `storage.load_listings()` / `save_listings()` (json), `storage.export_csv()` (`csv.DictWriter`) |
| VI | Regex and string normalisation | `validators.parse_price()` (`1.250 €/mes`), `parse_floor()` (`5ª planta`, `Bajo`), `parse_min_months()` (`1 A 11 MESES`), `parse_date()`, `strip_accents_and_case()` |
| VII | argparse with ≥ 5 subcommands, pathlib, backup | `main.py`: 9 subcommands; `pathlib.Path` throughout `storage.py`; `storage.backup()` |
| VIII–IX | Classes, inheritance, override, classmethod, staticmethod | `models.py`: `Listing` → `LongTermRental` / `SeasonalRental`; overridden `comparable_cost()`, `describe()`, `to_dict()`; `@classmethod from_dict()`; `@staticmethod is_valid_district()`. The reports call `comparable_cost()` on every listing without checking its type (polymorphism) |
| X | Separate modules | `main`, `validators`, `zones`, `models`, `reports`, `storage` |
| Latest | Web scraping with BeautifulSoup | Phase 2, planned: `scrape` command reading idealista pages into the same records |

## Tests

```bash
uv run python -m unittest discover -s tests
```

## Use of AI tools

As the course allows, we used generative AI and checked and tested everything it produced:

- Claude (Anthropic) helped write `reports.py`, `tests/test_reports.py` and this README.

## Team

Karim (models, project setup) · Issago (validators, sample data) · Mateo (storage, commands) · Karima (reports, README, pitch)
