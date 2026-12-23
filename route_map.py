"""Plot the imported station sequence without an external map service."""

from nicegui import ui
from plotly import graph_objects as go

from .components import heading, surface_card
from .theme import TURQUOISE


def usable_coordinates(stop):
    latitude, longitude = stop.get("latitude"), stop.get("longitude")
    return (isinstance(latitude, (int, float)) and isinstance(longitude, (int, float))
            and 6 <= latitude <= 38 and 68 <= longitude <= 98)


def route_map(segments):
    figure = go.Figure()
    omitted = 0
    for label, stops in segments:
        coordinates = [stop if usable_coordinates(stop) else None for stop in stops]
        omitted += coordinates.count(None)
        if any(coordinates):
            figure.add_scatter(
                x=[stop["longitude"] if stop else None for stop in coordinates],
                y=[stop["latitude"] if stop else None for stop in coordinates],
                text=[f"{stop['station_name']} ({stop['station_code']})" if stop else None for stop in coordinates],
                hovertemplate="%{text}<extra></extra>", name=label, mode="lines+markers",
                connectgaps=False, line={"color": TURQUOISE},
            )
    with surface_card():
        heading("Route map")
        if not figure.data:
            ui.label("No usable station coordinates are available for this route.")
            return
        ui.label("Station positions from the snapshot. Lines connect listed stations in order.")
        if omitted:
            ui.label(f"{omitted} station entries have unusable coordinates and are omitted.")
        figure.update_layout(template="plotly_dark", margin={"l": 45, "r": 12, "b": 45, "t": 12},
                             xaxis_title="Longitude", yaxis_title="Latitude")
        figure.update_yaxes(scaleanchor="x", scaleratio=1)
        ui.plotly(figure).classes("h-80 w-full min-w-0")


def journey_route(entries):
    segments = []
    for leg, schedule in entries:
        train = schedule["train"]
        stops = train["stops"]
        positions = {stop["station_code"]: index for index, stop in enumerate(stops)}
        first, last = positions.get(leg["source"]), positions.get(leg["destination"])
        if first is None or last is None or first >= last:
            continue
        segment = stops[first:last + 1]
        segments.append((train["code"], segment))
        start_km, end_km = segment[0].get("distance_km"), segment[-1].get("distance_km")
        with surface_card():
            heading(f"{train['code']} · Listed stops")
            if first == 0 and last == len(stops) - 1 and train.get("distance_km"):
                ui.label(f"Source route distance · {train['distance_km']:g} km")
            elif start_km is not None and end_km is not None and end_km > start_km:
                ui.label(f"Source distance for this leg · {end_km - start_km:g} km")
            if len(segment) > 2:
                ui.label(" → ".join(stop["station_name"] for stop in segment))
    route_map(segments)
