# Imported railway timetable

ALTRAIL INDIA can search a community-published Indian railway timetable snapshot alongside the synthetic demonstration. The collection date is unknown. Treat the results as historical schedule data and confirm services with Indian Railways before travelling.

## Source and files

The imported snapshot is Git revision `1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa` of [Indian-Railway-Data](https://github.com/prasenjit-27/Indian-Railway-Data/tree/1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa). The repository publishes the dataset under the [MIT license](https://github.com/prasenjit-27/Indian-Railway-Data/blob/1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa/LICENSE). Keep its copyright and license notice with redistributed copies. The [government timetable catalogue](https://data.gov.in/catalog/indian-railways-train-time-table) is a separate reference.

The snapshot was downloaded on 17 December 2026. This workspace contains the original `stations.json`, `trains.json`, `README.md` and `LICENSE`, along with `REVISION.txt`, under `data/real_railway/`. To reproduce on another machine, unpack the [pinned source archive](https://github.com/prasenjit-27/Indian-Railway-Data/archive/1dc0ddbc6a06b09ef69d4825ff3127c1f29640fa.zip) and place these source files in that directory. Put the revision above in `REVISION.txt`. The source files and generated databases are Git-ignored.

For the version-6 station coverage, additionally download the [BharatAtlas railway station directory, release r2](https://data.bharatlas.com/transport/ir-stations-merged/r2/IR_Stations_Merged.geojson) to `data/nationwide_sources/IR_Stations_Merged.geojson`. BharatAtlas attributes the underlying records to CRIS, PM GatiShakti and Wikidata and publishes the layer under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Retain that attribution and the source link when sharing a copy. The SHA-256 of the verified download is `ccef2b9847aa8fbed89e0648c1eac948cec49930c9bf1428835c0ac56e5cb871`. The import adds station-directory records and verified metadata; a station without an operating timetable is labelled accordingly. For the exact coverage, see the [upgrade report](NATIONWIDE_DATABASE_UPGRADE.md).

| Input | SHA-256 |
| --- | --- |
| `stations.json` | `885247a7bb3c3f7c3e75d80bc63717bc0b538203854fe981602683e85549efcd` |
| `trains.json` | `0b68c11a490f31f4d6fbde1ec7a8d05124f763794f8d670242f339d8cc3fc008` |

## Import and run locally

Use `START_ALTRAIL_INDIA.bat` from the workspace root to open the imported dashboard on [port 8080](http://127.0.0.1:8080/). Use `START_ALTRAIL_INDIA.bat -Synthetic` for the demonstration mode. The commands below run the imported timetable on separate ports for side-by-side use. Before updating an existing timetable, back up both its SQLite database and the account database using SQLite's backup API. Retain both source files and the supplementary directory before running the importer. A prior enriched import cannot be silently downgraded when the supplemental file is missing.

```cmd
.venv\Scripts\python.exe -m database.railway_import
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m uvicorn backend.api:imported_app --factory --host 127.0.0.1 --port 8083"
```

In a second CMD window:

```cmd
cmd /d /c "set SSLKEYLOGFILE=&& set ALTRAIL_BACKEND_URL=http://127.0.0.1:8083&& set ALTRAIL_FRONTEND_PORT=8084&& set ALTRAIL_TIMETABLE_MODE=imported&& .venv\Scripts\python.exe app.py"
```

Open the [parallel imported dashboard](http://127.0.0.1:8084/) or its [API docs](http://127.0.0.1:8083/docs). Stop the manual servers with Ctrl+C in their own windows.

The current importer writes to `data/railway_timetable_nationwide.db` in one transaction. It records the file hashes, revision, UTC import date, normalizer version and validation results. Matching imports retain their original metadata. The earlier `data/railway_timetable.db` is preserved. The expanded import supports one-letter station codes and retries rejected routes using only the published passenger events when untimed or explicitly equal-time points were the obstacle. Every retained date, time, station, sequence and declared terminal must pass validation. The application continues using the existing primary database for accounts, preferences, saved journeys and search history. See [coverage report](NATIONWIDE_COVERAGE.md) for actual counts and exclusions.

The imported planner uses the available timetable filters and leaves out fare and class filters when the snapshot has no verified fares. The search uses the weekly calendar and checks transfers. The Plotly map connects usable source coordinates in station order. It depicts station positions and leaves gaps for missing coordinates. Distances appear only where the source supplied usable numeric values. The routes remain subject to the bounds documented in the [research report](REAL_DATASET_RESEARCH_RESULTS.md).
