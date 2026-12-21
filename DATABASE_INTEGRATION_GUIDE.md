# Database integration

The active timetable file `data/railway_timetable_nationwide.db` contains stations, trains, ordered stops and operating weekdays. The previous `data/railway_timetable.db` remains available as a preserved historical database. Metadata tables hold source coordinates, route categories, whole-route distances, available stop distances and a separate catalogue of identifiable trains with invalid schedules. Station and train identifiers remain text. The stop-distance table refers to the train code and ordered stop key.

Imported mode opens the timetable database read-only. Accounts, sessions, preferences, history and saved journeys use `data/altrail_india.db`. That database also holds the original synthetic fixture. Saved imported journeys carry a dataset notice and analytic summaries select records from the current mode.

The offline importer validates both inputs, inserts rows in a SQLite transaction, checks foreign keys and stores the source hashes and import metadata. Matching imports use the recorded validation results. Updated imports replace the timetable in that separate file. Railway administration displays the import report in imported mode. CSV editing remains available in the synthetic workspace.

Backups before the V2 distance migration are `data/altrail_india_before_v2_details.db` and `data/railway_timetable_before_v2_details.db`. Both passed SQLite integrity checks. Keep account databases and backups local. Use the [dataset guide](REAL_DATASET_GUIDE.md) to rebuild the timetable from source.
