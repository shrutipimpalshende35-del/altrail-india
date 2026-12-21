"""Find nearby passenger stations using only recorded geographic coordinates."""

from math import asin, cos, radians, sin, sqrt

SEARCH_RADII = (10, 25, 50, 100)
EARTH_RADIUS_KM = 6371.0088
STATIONS_PER_STAGE = 4


def usable_coordinates(latitude, longitude):
    """Exclude missing coordinates and implausible points outside India."""
    return (latitude is not None and longitude is not None
            and 6 <= latitude <= 38 and 67 <= longitude <= 99)


def haversine_km(first, second):
    latitude, longitude = map(radians, first)
    target_latitude, target_longitude = map(radians, second)
    chord = sin((target_latitude - latitude) / 2) ** 2 + cos(latitude) * cos(target_latitude) * sin((target_longitude - longitude) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(min(1, chord)))


def nearby_stations(connection, code, radius, *, arriving=False):
    """Return ordered (station, straight-line km) pairs after a bounding-box check."""
    point = connection.execute("SELECT latitude,longitude FROM station_metadata WHERE code=?", (code,)).fetchone()
    if point is None or not usable_coordinates(*point):
        return None
    latitude, longitude = point
    lat_delta = radius / 110
    lon_delta = radius / (110 * cos(radians(latitude)))
    candidates = connection.execute(
        """SELECT m.code,m.latitude,m.longitude FROM station_metadata m
           WHERE m.code<>? AND m.latitude BETWEEN ? AND ? AND m.longitude BETWEEN ? AND ?
             AND EXISTS (SELECT 1 FROM train_stops s JOIN service_days d ON d.train_code=s.train_code
                         WHERE s.station_code=m.code AND (CASE WHEN ? THEN s.arrival ELSE s.departure END) IS NOT NULL
                           AND (s.arrival IS NULL OR s.departure IS NULL OR s.arrival<>s.departure))""",
        (code, latitude-lat_delta, latitude+lat_delta, longitude-lon_delta, longitude+lon_delta, arriving),
    )
    matches = []
    for candidate in candidates:
        if usable_coordinates(candidate[1], candidate[2]):
            km = haversine_km(point, (candidate[1], candidate[2]))
            # Identical source coordinates can be placeholders shared by different stations.
            if 0 < km <= radius:
                matches.append((candidate[0], round(km, 2)))
    return sorted(matches, key=lambda row: (row[1], row[0]))


def mapped_terminals(connection, code):
    city = connection.execute("SELECT city FROM stations WHERE code=?", (code,)).fetchone()
    if not city or not city[0]:
        return []
    return [row[0] for row in connection.execute(
        "SELECT code FROM stations WHERE city=? COLLATE NOCASE AND code<>? ORDER BY code", (city[0], code))]
