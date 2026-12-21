"""Public station, train, timetable and fare service functions."""

from database.db import connect
from database.repositories import read_trains, search_stations, train_catalog
import re


def stations(path, query="", limit=50, offset=0, *, readonly=False):
    with connect(path, readonly=readonly) as connection:
        if readonly:
            query = {"nagpur junction": "NGP", "pune junction": "PUNE",
                     "mumbai csmt": "CSMT", "mumbai central": "MMCT"}.get(query.strip().casefold(), query)
            term = query.strip()
            has_aliases = connection.execute("SELECT 1 FROM sqlite_master WHERE name='station_name_aliases'").fetchone()
            alias_match = ("OR EXISTS (SELECT 1 FROM station_name_aliases a WHERE a.code=s.code "
                           "AND instr(lower(a.name), lower(:term))>0)" if has_aliases else "")
            alias_exact = ("OR EXISTS (SELECT 1 FROM station_name_aliases a WHERE a.code=s.code "
                           "AND lower(a.name)=lower(:term))" if has_aliases else "")
            expanded_name = ("trim(replace(replace(replace(' ' || replace(lower(s.name), '.', '') || ' ', "
                             "' jn ', ' junction '), ' term ', ' terminus '), ' trm ', ' terminus '))")
            rows = connection.execute(
                f"""SELECT s.code, s.name, s.city, m.state, EXISTS (
                       SELECT 1 FROM train_stops p JOIN service_days d ON d.train_code=p.train_code
                       WHERE p.station_code=s.code AND
                         (p.arrival IS NULL OR p.departure IS NULL OR p.arrival<>p.departure)
                   ) AS has_services
                   FROM stations s LEFT JOIN station_metadata m ON m.code=s.code
                   WHERE instr(lower(s.code || ' ' || s.name || ' ' || s.city), lower(:term)) > 0
                      OR instr({expanded_name}, lower(:term)) > 0
                      {alias_match} OR :term = ''
                   ORDER BY CASE WHEN s.code=upper(:term) THEN 0 ELSE 1 END,
                            CASE WHEN lower(s.name)=lower(:term) OR {expanded_name}=lower(:term) {alias_exact} THEN 0 ELSE 1 END,
                            has_services DESC, CASE WHEN instr(lower(s.name),lower(:term))=1 THEN 0 ELSE 1 END,
                            s.code LIMIT :limit OFFSET :offset""", {"term": term, "limit": limit, "offset": offset},
            )
            result = []
            for row in rows:
                item = dict(row)
                if item["code"] == "NGP":
                    item["name"] = "Nagpur Junction"
                else:
                    item["name"] = re.sub(r"\b(JN|TERM|TRM)\b", lambda match: "Junction" if match[0].upper() == "JN" else "Terminus",
                                          item["name"], flags=re.IGNORECASE)
                result.append(item)
            return result
        return search_stations(connection, query, limit, offset)


def trains(path, query="", limit=50, station=None, *, readonly=False):
    with connect(path, readonly=readonly) as connection:
        if readonly and connection.execute("SELECT 1 FROM sqlite_master WHERE name='unverified_trains'").fetchone():
            from database.railway_import import canonical_station

            station = canonical_station(station) if station is not None else None
            term = query.strip()
            return [dict(row) for row in connection.execute(
                """SELECT code,name,schedule_available FROM (
                       SELECT code,name,EXISTS (SELECT 1 FROM service_days WHERE train_code=trains.code) AS schedule_available
                       FROM trains WHERE ? IS NULL OR EXISTS (SELECT 1 FROM train_stops
                           WHERE train_code=trains.code AND station_code=?
                           AND (arrival IS NULL OR departure IS NULL OR arrival<>departure)
                           AND EXISTS (SELECT 1 FROM service_days WHERE train_code=trains.code))
                       UNION ALL SELECT code,name,0 FROM unverified_trains WHERE ? IS NULL
                   ) WHERE instr(lower(code || ' ' || name),lower(?))>0 OR ?=''
                   ORDER BY CASE WHEN code=upper(?) THEN 0 ELSE 1 END, schedule_available DESC, code LIMIT ?""",
                (station, station, station, term, term, term, limit),
            )]
        return train_catalog(connection, query, limit, station)


def fare_catalog(path, code, *, readonly=False):
    with connect(path, readonly=readonly) as connection:
        return [dict(row) for row in connection.execute(
            "SELECT source, destination, travel_class, amount_paise FROM fares WHERE train_code=? ORDER BY source, destination, travel_class",
            (code.upper(),),
        )]


def timetable(path, code, *, imported=False):
    with connect(path, readonly=imported) as connection:
        train = read_trains(connection, code.upper()).get(code.upper())
        if imported and train is None and connection.execute(
                "SELECT 1 FROM sqlite_master WHERE name='unverified_trains'").fetchone():
            rejected = connection.execute("SELECT code,name,reason FROM unverified_trains WHERE code=?",
                                          (code.upper(),)).fetchone()
            if rejected:
                return {**dict(rejected), "stops": [], "weekdays": [], "schedule_available": False}
        if train and imported:
            from dataclasses import asdict
            row = connection.execute("SELECT category FROM train_metadata WHERE code=?", (train.code,)).fetchone()
            coordinates = {
                item["position"]: dict(item)
                for item in connection.execute(
                    """SELECT s.position, names.name AS station_name, m.latitude, m.longitude, d.distance_km
                       FROM train_stops s JOIN stations names ON names.code=s.station_code
                       LEFT JOIN station_metadata m ON m.code=s.station_code
                       LEFT JOIN stop_distance d ON d.train_code=s.train_code AND d.position=s.position
                       WHERE s.train_code=?""", (train.code,),
                )
            }
            total = connection.execute("SELECT distance_km FROM train_distance WHERE train_code=?", (train.code,)).fetchone()
            result = asdict(train)
            result["stops"] = [{**point, **coordinates[point["position"]]} for point in result["stops"]]
            return {**result, "category": row[0] if row else None, "distance_km": total[0] if total else None,
                    "schedule_available": bool(train.weekdays)}
        return train


def estimated_fares(path, code, source, destination, *, readonly=False):
    with connect(path, readonly=readonly) as connection:
        return [dict(row) for row in connection.execute(
            """SELECT travel_class, amount_paise FROM fares
               WHERE train_code=? AND source=? AND destination=? ORDER BY amount_paise, travel_class""",
            (code.upper(), source.upper(), destination.upper()),
        )]
