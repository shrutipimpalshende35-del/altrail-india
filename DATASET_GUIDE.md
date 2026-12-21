# Demonstration railway dataset

The five UTF-8 files under `data/demo/` were authored for ALTRAIL INDIA. Station codes and cities provide Indian railway context. The ten SYN services, timetables, operation days and fares are synthetic. They provide no verified schedule, booking or seat information. No external railway API is used.

| File | Records | Columns and meaning |
| --- | ---: | --- |
| `stations.csv` | 10 | `code,name,city`. Station codes are unique and normalized to uppercase. |
| `trains.csv` | 10 | `code,name`. A code identifies a scheduled service before a dated run is selected. |
| `train_stops.csv` | 22 | `train_code,position,station_code,arrival,arrival_day,departure,departure_day`. Positions start at 1. Times are HH:MM in IST and offsets range from 0 through 3. Leave the two arrival cells empty at the first stop and the two departure cells empty at the last. |
| `service_days.csv` | 13 | `train_code,weekday`. Monday is 0 and Sunday is 6. The weekday applies to the run’s first departure even when passengers board after midnight. |
| `fares.csv` | 15 | `train_code,source,destination,travel_class,amount_paise`. The fare is an estimate for an exact forward stop pair and class. One rupee equals 100 paise. Accepted classes are Sleeper, AC 3 Tier, AC 2 Tier and AC Chair Car. |

Examples cover Maharashtra, Delhi, Gujarat, West Bengal, Tamil Nadu, Karnataka and Goa. Madgaon is deliberately isolated. SYN02 arrives in Vadodara at noon on Monday. The SYN04 departure at 12:10 fails the connection floor, while SYN03 leaves at 12:35. SYN07 starts in Pune late Monday and reaches Nagpur Tuesday morning. SYN01 stops at Vadodara on the same run, so the Delhi to Mumbai itinerary has zero changes.

## Initialize or import

From the workspace root in Windows CMD:

```cmd
.venv\Scripts\python.exe -m database.seed
.venv\Scripts\python.exe -m backend.demo
```

The database is `data/altrail_india.db`. Re-running the bundled seed preserves records and accounts. Use `-m database.seed --csv-dir data\demo` to exercise the general CSV importer. It accepts matching records and additional valid rows in a transaction. Conflicting edits require the admin endpoints. The importer reports row counts for readable data, format problems by file, and row or key errors where available. A rejected bundle writes an import log and commits zero railway rows. Restore any deliberate edits only with an explicitly authorized data change.

## Optional expanded timetable

The expanded fixture preserves all 70 original records and adds five fictional corridors associated with Maharashtra, Gujarat, Bengal, Karnataka and Tamil Nadu. It includes 50 stations, 100 synthetic services, 257 stop records, 103 weekday records and 415 estimated fares. The new station codes start with `X`, and the new train codes start with `SYNX`. Four successive Monday trains form the three-change journey, with an intentionally invalid 10-minute shortcut. Tuesday has multiple direct alternatives, Wednesday has a direct end-to-end service, and Friday has an overnight example. The corridors remain disconnected from each other.

```cmd
.venv\Scripts\python.exe -m research.expanded_dataset
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m research.release_evaluation"
```

The generated CSVs are in `data/expanded/`. The evaluator uses temporary databases. For an isolated interactive timetable, launch `.venv\Scripts\python.exe -m uvicorn research.expanded_dataset:expanded_app --factory --host 127.0.0.1 --port 8082`. It seeds only `data/altrail_india_expanded.db`. If desired, run the manual frontend with `ALTRAIL_BACKEND_URL=http://127.0.0.1:8082` in the same CMD process. The Windows launcher continues to use the primary fixture. Keep expanded data out of the primary database and its account records.

## Optional expanded city demonstration

The city demo reuses the 50-station, 100-service research fixture and adds Hyderabad Deccan (`HYB`) plus eight `SYNC` synthetic services linking Pune, Mumbai, Delhi, Nagpur, Hyderabad, Bengaluru and Chennai. The resulting fixture has **51 stations, 108 services, 273 stops, 121 operating-day rows and 431 estimated fares**. The original research fixture and the primary timetable remain available separately. The city demo stores its own accounts and records in `data/altrail_india_city_demo.db`.

From the project directory in Windows CMD, start the city demo API in one window. This is an alternative to running the original research fixture API on the same port.

```cmd
cmd /d /c "set SSLKEYLOGFILE=&& .venv\Scripts\python.exe -m uvicorn research.expanded_dataset:city_demo_app --factory --host 127.0.0.1 --port 8082"
```

If the primary dashboard is already running, stop only its frontend using the [startup guide](STARTUP_GUIDE.md). Then start the same dashboard with the city demo API in a second CMD window.

```cmd
cmd /d /c "set SSLKEYLOGFILE=&& set ALTRAIL_BACKEND_URL=http://127.0.0.1:8082&& .venv\Scripts\python.exe app.py"
```

Open [the local dashboard](http://127.0.0.1:8080/). The status line names the expanded city demo. Stop the manually started windows with Ctrl+C. Use the usual launcher to return to the primary timetable.

On Thursday, 17 December 2026, the primary timetable cannot take `PUNE` to `CSMT` in that direction on any date. Its corridor service `SYN10` runs `CSMT` to `PUNE` on Mondays and Wednesdays. The city demo adds `SYNC01` from `PUNE` at 08:00 to `CSMT` at 11:30 IST on Thursdays and Saturdays, with a ₹380 Sleeper estimate and a ₹620 AC 3 Tier estimate. On Friday, 18 December, `NGP` to `MAS` via `HYB` and `SBC` is a two-transfer example in the city demo. These timetables, identifiers and fares are for demonstration.
