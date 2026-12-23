"""Supplement the timetable station directory with attributed geographic records."""

from collections import Counter, defaultdict
from math import asin, cos, radians, sin, sqrt
import json
import re


SOURCE = "https://bharatlas.com/view/ir_stations"
DOWNLOAD = "https://data.bharatlas.com/transport/ir-stations-merged/r2/IR_Stations_Merged.geojson"
LICENSE = "CC-BY-4.0"
# These two identities were independently checked against the Ministry's public
# passenger-station directory, pages 116 and 119. Only the licensed geographic
# source is imported. The low-confidence location is left unavailable.
CORROBORATED_STATES = {"NHLN": "Arunachal Pradesh", "JRBM": "Manipur"}
CORROBORATION_SOURCE = "https://indianrailways.gov.in/station_name.pdf"


def clean_text(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def canonical_state(value):
    state = clean_text(value)
    if state is None:
        return None
    aliases = {"ap": "Andhra Pradesh", "andhrapradesh": "Andhra Pradesh", "mh": "Maharashtra",
               "up": "Uttar Pradesh", "uttarpradesh": "Uttar Pradesh", "uttarprdesh": "Uttar Pradesh",
               "chhatisgarh": "Chhattisgarh", "orissa": "Odisha", "delhi nct": "Delhi",
               "tamilnadu": "Tamil Nadu", "westbengal": "West Bengal"}
    return aliases.get(state.casefold(), state.title())


def usable_point(lat, lon):
    return (type(lat) in (int, float) and type(lon) in (int, float)
            and 6 <= lat <= 38 and 67 <= lon <= 99)


def distance_km(first, second):
    lat, lon = map(radians, first)
    other_lat, other_lon = map(radians, second)
    h = sin((lat-other_lat)/2)**2 + cos(lat)*cos(other_lat)*sin((lon-other_lon)/2)**2
    return 6371.0088 * 2 * asin(sqrt(min(1, h)))


def name_key(value):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(junction|jn|halt|railway station|station)\b", "", value.lower()))


def merge_directory(path, stations, metadata, canonical_station):
    """Add independently coded stations and fill missing fields on compatible matches."""
    collection = json.loads(path.read_text(encoding="utf-8-sig"))
    if (not isinstance(collection, dict) or collection.get("type") != "FeatureCollection"
            or not isinstance(collection.get("features"), list)):
        raise ValueError("Station supplement must be a GeoJSON FeatureCollection.")
    candidates = defaultdict(list)
    counts = Counter(raw_records=len(collection["features"]))
    for feature in collection["features"]:
        if not isinstance(feature, dict) or not isinstance(feature.get("properties"), dict) or not isinstance(feature.get("geometry"), dict):
            counts["excluded_unconfirmed_records"] += 1
            continue
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        raw_code = clean_text(properties.get("stn_code"))
        name = clean_text(properties.get("sttnname"))
        coordinates = geometry.get("coordinates")
        corroborated = raw_code in CORROBORATED_STATES and canonical_state(properties.get("state")) == CORROBORATED_STATES[raw_code]
        weak_location = properties.get("match_confidence") == "low"
        if (not raw_code or not re.fullmatch(r"[A-Z0-9]{1,8}", raw_code)
                or raw_code != clean_text(properties.get("sttncode")) or not name
                or properties.get("code_source") not in ("GatiShakti", "IRGIS")
                or properties.get("match_method") != "code"
                or (properties.get("match_confidence") not in ("high", "medium") and not (weak_location and corroborated))
                or geometry.get("type") != "Point" or not isinstance(coordinates, list)
                or len(coordinates) != 2 or not usable_point(coordinates[1], coordinates[0])):
            counts["excluded_unconfirmed_records"] += 1
            continue
        key = canonical_station(raw_code)
        candidates[key].append((name, clean_text(properties.get("city")), canonical_state(properties.get("state")),
                                clean_text(properties.get("railway")), None if weak_location else coordinates[1],
                                None if weak_location else coordinates[0], corroborated))

    station_map = {row[0]: row for row in stations}
    meta_map = {row[0]: row for row in metadata}
    aliases = []
    provenance = []
    for key, matches in sorted(candidates.items()):
        if len(matches) != 1:
            counts["excluded_ambiguous_codes"] += len(matches)
            continue
        name, city, state, zone, lat, lon, corroborated = matches[0]
        counts["accepted_unique_codes"] += 1
        if key not in station_map:
            station_map[key] = (key, name, city.title() if city else "")
            meta_map[key] = (key, state, zone, None, lat, lon)
            provenance.append((key, "directory"))
            counts["added_stations"] += 1
            if lat is None:
                counts["corroborated_identities_without_coordinates"] += 1
            continue
        _, former_name, former_city = station_map[key]
        _, former_state, former_zone, address, old_lat, old_lon = meta_map[key]
        # Reject spatially inconsistent code matches. Without prior coordinates,
        # require compatible recorded names before attaching new metadata.
        has_point = usable_point(old_lat, old_lon)
        if ((has_point and lat is not None and distance_km((old_lat, old_lon), (lat, lon)) > 10)
                or (not has_point and name_key(name) != name_key(former_name))):
            counts["excluded_conflicting_matches"] += 1
            continue
        if name.casefold() != former_name.casefold():
            aliases.append((key, name))
        next_city = former_city or (city.title() if city else "")
        next_state = state if corroborated else former_state or state
        next_meta = (key, next_state, former_zone or zone, address,
                     old_lat if has_point else lat, old_lon if has_point else lon)
        if next_city != former_city:
            counts["filled_cities"] += 1
        if next_meta[1] and not former_state:
            counts["filled_states"] += 1
        if corroborated and former_state and next_state != former_state:
            counts["corrected_corroborated_states"] += 1
        if not has_point and lat is not None:
            counts["filled_coordinates"] += 1
        if next_city != former_city or next_meta != meta_map[key] or name.casefold() != former_name.casefold():
            provenance.append((key, "enriched"))
        station_map[key] = (key, former_name, next_city)
        meta_map[key] = next_meta

    counts["name_aliases"] = len(aliases)
    return list(station_map.values()), list(meta_map.values()), aliases, provenance, dict(counts)
