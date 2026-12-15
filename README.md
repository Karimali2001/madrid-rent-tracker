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

`data/sample.json` holds 40 made-up listings across Madrid's districts, so every report has something to show. Copy it to `data/records.json`, the file the tool uses:

```bash
cp data/sample.json data/records.json
uv run madrid-rent-tracker report ranking
```

This replaces any listings you already saved.

## Commands

Listings are saved in `data/records.json`. Run the commands from the project folder.

| Command | What it does | Example |
|---|---|---|
| `add` | Add a listing | `uv run madrid-rent-tracker add --kind seasonal --barrio "Ciudad Jardín" --price 1250 --m2 55 --rooms 1 --baths 1 --min-months 3 --bills-included yes` |
| `list` | List and filter listings, like idealista's search | `uv run madrid-rent-tracker list --district Tetuán --rooms 2 --with lift --max-price 1300` |
| `show` | Show every field of one listing | `uv run madrid-rent-tracker show 1` |
| `update` | Change any field, for example the status | `uv run madrid-rent-tracker update 1 --status visited` |
| `delete` | Remove a listing by ID | `uv run madrid-rent-tracker delete 2` |
| `report` | Run one of the four reports below | `uv run madrid-rent-tracker report ranking` |
| `export` | Write all listings to `exports/listings.csv` | `uv run madrid-rent-tracker export` |
| `backup` | Copy the data file to `data/backups/` with the date and time in its name | `uv run madrid-rent-tracker backup` |

### Options for `add` and `update`

`add` needs the first six. `update` needs the ID and only the options you want to change.

| Option | Flag |
|---|---|
| Rental type | `--kind long-term` or `--kind seasonal` |
| Barrio | `--barrio Sol` (the tool finds the district) |
| Price (€/month) | `--price 1250` (`1.250` and `1,250` also work) |
| Size (m²) | `--m2 55` |
| Rooms, bathrooms | `--rooms 1`, `--baths 1` |
| District | `--district Centro` |
| Property type | `--type piso` (piso, apartamento, ático, dúplex, estudio, casa o chalet) |
| Floor | `--floor 3` or `--floor bajo` |
| Features | `--lift yes`, `--furnished no` (also `--air-conditioning`, `--terrace`, `--parking`, `--exterior`) |
| Seasonal only | `--min-months 3`, `--bills-included yes` |
| Tracking | `--status contacted` (seen, contacted, visited, rejected), `--date-seen 2026-12-14`, `--source idealista`, `--url ...` |

### Filters for `list`

| Filter | Flag |
|---|---|
| District, barrio | `--district Tetuán`, `--barrio Guindalera` |
| Price (€/month) | `--min-price 900 --max-price 1300` |
| Minimum size (m²) | `--min-m2 50` |
| Property type | `--type piso` |
| Rooms, bathrooms (at least) | `--rooms 2`, `--baths 2` |
| Rental type | `--kind long-term` or `--kind seasonal` |
| Status | `--status visited` |
| Features | `--with lift furnished` (also `air_conditioning`, `terrace`, `parking`) |
| Sort | `--sort price` or `--sort price_m2` |

District and barrio names can be typed without accents or capitals: `chamberi` becomes **Chamberí**.

## Reports

Every report uses the **real monthly cost** of each listing. A long-term rental never includes bills, so the tool adds an estimate (€2 per m² a month). A seasonal rental costs just its rent when bills are included. Without this, a seasonal flat with bills would look more expensive than it really is.

**1. District ranking:** median real €/m² per district, cheapest first.

```
$ uv run madrid-rent-tracker report ranking
 #  District              Listings  Median €/m²
 1  Villaverde                   1         13.7  ██████████████
 2  Puente de Vallecas           2         15.6  ████████████████
 3  Barajas                      1         15.7  ████████████████
 4  Carabanchel                  2         16.1  █████████████████
 5  Latina                       2         16.4  █████████████████
 6  Fuencarral-El Pardo          1         17.0  ██████████████████
 7  Usera                        3         17.1  ██████████████████
 8  Hortaleza                    1         17.3  ██████████████████
 9  Ciudad Lineal                2         18.5  ███████████████████
10  Arganzuela                   2         21.5  ██████████████████████
11  Tetuán                       4         21.6  ██████████████████████
12  Retiro                       2         22.2  ███████████████████████
13  Chamartín                    3         22.6  ████████████████████████
14  Moncloa-Aravaca              2         23.8  █████████████████████████
15  Chamberí                     4         26.3  ███████████████████████████
16  Salamanca                    3         27.7  █████████████████████████████
17  Centro                       5         28.8  ██████████████████████████████
€/m² uses the real monthly cost: rent plus estimated bills.
```

**2. Where can I afford?** How many listings in each district fit a budget, with bills.

```
$ uv run madrid-rent-tracker report budget --max 1100 --kind seasonal
Seasonal rentals at or under €1,100 a month with bills:
Moncloa-Aravaca       1 of 1 listing fit    cheapest €750
Usera                 1 of 1 listing fit    cheapest €820
Tetuán                1 of 1 listing fit    cheapest €950
Centro                0 of 2 listings fit   cheapest €1,150
Arganzuela            0 of 1 listing fit    cheapest €1,200
Chamartín             0 of 1 listing fit    cheapest €1,250
Chamberí              0 of 1 listing fit    cheapest €1,300
Salamanca             0 of 1 listing fit    cheapest €2,010
3 listing(s) fit your budget in total.
```

**3. Good deal finder:** listings at least 10% below or above their district's median €/m² (change it with `--min-diff 15`). A district needs at least 2 listings.

```
$ uv run madrid-rent-tracker report deals
#14  Long-term in Salamanca              €1,370  18% below the district median
#5   Long-term in Centro                 €1,070  17% below the district median
#11  Long-term in Chamberí               €1,370  13% below the district median
#9   Long-term in Tetuán                 €1,580  12% above the district median
#32  Long-term in Usera                  €1,000  17% above the district median
#16  Seasonal in Salamanca               €2,010  32% above the district median
```

**4. What a feature is worth:** median real €/m² of listings with and without each feature. Listings where the feature is unknown are left out.

```
$ uv run madrid-rent-tracker report features
Feature             With   Without   Difference
Lift                22.6      17.5         +29%
Furnished           23.4      20.0         +17%
Air conditioning    22.6      20.0         +13%
Parking             21.8      22.0          -1%
Exterior            21.9      22.8          -4%
Terrace             20.9      22.0          -5%
Values are median real €/m² (rent plus estimated bills).
```

*(Outputs from `data/sample.json`.)*

## How it's built

```
src/madrid_rent_tracker/
├── main.py        argparse: reads the command and calls the other modules
├── commands.py    what add, list, show, update and delete do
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
| I | uv project, `src/` layout, type hints and docstrings | `pyproject.toml`, `uv.lock`, `src/madrid_rent_tracker/` |
| II | Never crash on bad input | `validators.py` raises a clear `ValueError` for unknown districts, negative prices, bad dates…; `main.py` prints the message instead of a traceback; `reports.check_budget_options()` |
| III | dict, set, nested structures | `zones.DISTRICT_BARRIOS` (dict of district → set of barrios), `zones.DISTRICTS` (set), listings stored as a dict by ID, each one a nested dict |
| IV | Comprehensions, `sorted` with lambda, `enumerate` | `reports.ranking_rows()`, `reports.features_rows()`, `reports.deals_rows()` |
| V | JSON store, CSV export | `storage.load_listings()` / `save_listings()` (json), `storage.export_csv()` (`csv.DictWriter`) |
| VI | Regex and string normalisation | `validators.parse_price()` (`1.250 €/mes`, `1,250`), `parse_floor()` (`5ª planta`, `Bajo`), `parse_min_months()` (`1 A 11 MESES`), `parse_date()`, `strip_accents_and_case()` |
| VII | argparse with ≥ 5 subcommands, pathlib, backup | `main.build_parser()`: 8 subcommands; `pathlib.Path` in `storage.py`; `storage.backup()` |
| VIII–IX | Classes, inheritance, override, classmethod, staticmethod | `models.py`: `Listing` → `LongTermRental` / `SeasonalRental`; overridden `comparable_cost()`, `describe()`, `to_dict()`; `@classmethod from_dict()`; `@staticmethod is_valid_district()`. `commands.list_listings()` calls `describe()` and the reports call `comparable_cost()` on every listing without checking its type (polymorphism) |
| X | Separate modules | `main`, `commands`, `validators`, `zones`, `models`, `reports`, `storage` |
| Latest | Web scraping with BeautifulSoup | Phase 2, planned: `scrape` command reading idealista pages into the same records |

## Tests

```bash
uv run python -m unittest discover -s tests
```

## Use of AI tools

As the course's AI policy asks, we acknowledge our use of generative AI. We checked and tested everything it produced:
We acknowledge the use of [Claude](https://claude.ai) to further validate and fine tune `reports.py`, `tests/test_reports.py`, `storage.py`, `commands.py`, `main.py`, this README and the pitch slides.

## Team

Karim (models, project setup, storage, commands) · Issago (validators, sample data) · Mateo (first storage and command-line prototype, pitch) · Karima (reports, README, pitch)
