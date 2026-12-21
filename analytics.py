"""Aggregate actual authenticated search attempts and their top demo result."""

from database.db import connect


def overview(path, *, imported=False) -> dict:
    with connect(path) as connection:
        connection.execute("""
            CREATE TEMP TABLE active_history AS SELECT * FROM search_history
            WHERE coalesce(json_extract(request_json, '$.dataset_mode'), 'synthetic') = ?
            """, ("imported" if imported else "synthetic",))
        counts = {}
        for label, field in (
            ("sources", "source"), ("destinations", "destination"), ("dates_utc", "date(created_at)"),
            ("preferences", "preference"), ("transfer_counts", "changes"),
        ):
            counts[label] = [dict(row) for row in connection.execute(
                f"""SELECT {field} AS value, count(*) AS count FROM active_history WHERE {field} IS NOT NULL
                    GROUP BY {field} ORDER BY count DESC, value"""
            )]
        averages = dict(connection.execute(
            "SELECT avg(fare_paise) AS average_fare_paise, avg(duration_minutes) AS average_duration_minutes FROM active_history"
        ).fetchone())
        for label, field in (("fare_distribution", "fare_paise"), ("duration_distribution", "duration_minutes")):
            counts[label] = [dict(row) for row in connection.execute(
                f"SELECT {field} AS value, count(*) AS count FROM active_history WHERE {field} IS NOT NULL GROUP BY {field} ORDER BY {field}"
            )]
        counts["route_types"] = [dict(row) for row in connection.execute(
            """SELECT CASE WHEN changes IS NULL THEN 'No feasible result'
                        WHEN changes=0 THEN 'Direct' ELSE 'Connecting' END AS value, count(*) AS count
               FROM active_history GROUP BY value ORDER BY value"""
        )]
    return {**counts, **averages}
