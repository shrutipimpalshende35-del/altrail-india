"""Administration UI sandbox for disposable, session-local records."""

import csv
from datetime import time
from io import StringIO
from math import isfinite

from nicegui import ui

from .components import MUTED, action, empty_state, heading, notice, primary_button, surface_card
from .demo_data import DEMO_STATIONS, TRAINS

SCHEMAS = {
    "Stations": ("code", "name"),
    "Trains": ("number", "name"),
    "Schedules": ("id", "train", "source", "destination", "departure", "arrival"),
    "Fares": ("id", "train", "class", "estimated_fare"),
}


def initial_tables() -> dict[str, list[dict[str, str]]]:
    return {
        "Stations": [dict(code=code, name=name) for code, name in DEMO_STATIONS.items()],
        "Trains": [dict(number=leg.number, name=leg.name) for leg in TRAINS],
        "Schedules": [
            dict(id=f"S-{index}", train=leg.number, source=leg.source, destination=leg.destination,
                 departure=leg.departure.strftime("%H:%M"), arrival=leg.arrival.strftime("%H:%M"))
            for index, leg in enumerate(TRAINS, 1)
        ],
        "Fares": [
            {"id": f"F-{index}", "train": leg.number, "class": "Demo class", "estimated_fare": str(leg.fare)}
            for index, leg in enumerate(TRAINS, 1) if leg.fare is not None
        ],
    }


def validate_row(dataset, row, existing, tables) -> str | None:
    if any(not row[field] for field in SCHEMAS[dataset]):
        return "Complete every field."
    key = SCHEMAS[dataset][0]
    if any(item[key].casefold() == row[key].casefold() for item in existing):
        return f"The {key} must be unique."
    if dataset in ("Schedules", "Fares") and row["train"] not in {item["number"] for item in tables["Trains"]}:
        return "Use a train number listed in this demo administration session."
    if dataset == "Schedules":
        stations = {item["code"] for item in tables["Stations"]}
        if row["source"] not in stations or row["destination"] not in stations or row["source"] == row["destination"]:
            return "Use two different station codes listed in this session."
        try:
            time.fromisoformat(row["departure"])
            time.fromisoformat(row["arrival"])
        except ValueError:
            return "Enter valid departure and arrival times such as 07:30."
    if dataset == "Fares":
        try:
            amount = float(row["estimated_fare"])
        except ValueError:
            return "Enter a numeric estimated fare."
        if not isfinite(amount) or amount <= 0:
            return "Estimated fare must be greater than zero."
    return None


def parse_import(dataset, content, tables) -> list[dict[str, str]]:
    if len(content) > 100_000:
        raise ValueError("Use a smaller CSV preview of at most 100,000 characters.")
    reader = csv.DictReader(StringIO(content.strip()), strict=True)
    if reader.fieldnames != list(SCHEMAS[dataset]):
        raise ValueError("Use the exact header shown in the import dialog.")
    proposed = []
    for line, record in enumerate(reader, 2):
        if None in record:
            raise ValueError(f"Row {line} has extra columns.")
        row = {field: (value or "").strip() for field, value in record.items()}
        error = validate_row(dataset, row, tables[dataset] + proposed, tables)
        if error:
            raise ValueError(f"Row {line}. {error}")
        proposed.append(row)
    if not proposed:
        raise ValueError("Add at least one CSV data row.")
    return proposed


def admin_preview(state) -> None:
    heading("Admin Preview", level=1)
    notice("Demonstration workspace. Administrator authentication and permissions are pending. Changes affect only disposable sample records in this session.")
    if not state.admin_tables:
        state.admin_tables = initial_tables()
    tables = state.admin_tables
    with surface_card():
        heading("Railway dataset management")
        with ui.element("div").classes("grid gap-3 sm:grid-cols-2"):
            dataset = ui.select(list(SCHEMAS), value="Stations", label="Manage dataset").props("outlined")
            query = ui.input("Search records").props("outlined clearable")

    def editor(original=None) -> None:
        selected = dataset.value
        with ui.dialog() as dialog, surface_card().classes("max-w-xl"):
            heading(("Edit" if original else "Add") + " sample record")
            inputs = {
                field: ui.input(field.replace("_", " ").capitalize(), value=original[field] if original else "").props("outlined")
                for field in SCHEMAS[selected]
            }
            if original:
                inputs[SCHEMAS[selected][0]].disable()
            status = ui.label().props("role=status")

            def save() -> None:
                row = {field: element.value.strip() for field, element in inputs.items()}
                error = validate_row(selected, row, [item for item in tables[selected] if item is not original], tables)
                if error:
                    status.set_text(error)
                    return
                if original is None:
                    tables[selected].append(row)
                else:
                    original.update(row)
                dialog.close()
                records.refresh()
                ui.notify("Sample record saved in this session.", type="positive")

            with ui.row().classes("gap-2"):
                primary_button("Save sample record", on_click=save)
                action("Cancel", dialog.close)
        dialog.open()

    def confirm_remove(row) -> None:
        selected = dataset.value
        with ui.dialog() as dialog, surface_card().classes("max-w-md"):
            heading("Delete sample record?")
            ui.label("This removes the selected record from this session’s demo dataset.")
            status = ui.label().props("role=status")

            def remove() -> None:
                key = row[SCHEMAS[selected][0]]
                if selected == "Stations" and any(key in (item["source"], item["destination"]) for item in tables["Schedules"]):
                    status.set_text("Remove the associated sample schedules first.")
                    return
                if selected == "Trains" and any(item["train"] == key for group in ("Schedules", "Fares") for item in tables[group]):
                    status.set_text("Remove the associated sample schedules and fares first.")
                    return
                tables[selected].remove(row)
                dialog.close()
                records.refresh()
                ui.notify("Sample record removed.", type="positive")

            with ui.row().classes("gap-2"):
                primary_button("Delete sample record", on_click=remove)
                action("Cancel", dialog.close)
        dialog.open()

    def import_dialog() -> None:
        selected = dataset.value
        with ui.dialog() as dialog, surface_card().classes("max-w-xl"):
            heading(f"Import sample {selected.lower()} CSV")
            ui.label("Paste CSV content. Use the following header in order.").classes(f"text-sm {MUTED}")
            ui.label(",".join(SCHEMAS[selected])).classes("break-all font-mono text-sm")
            content = ui.textarea("CSV content").props("outlined").classes("w-full")
            status = ui.label().props("role=status")

            def stage() -> None:
                try:
                    proposed = parse_import(selected, content.value, tables)
                except (ValueError, csv.Error) as error:
                    status.set_text(str(error))
                    return
                tables[selected].extend(proposed)
                dialog.close()
                records.refresh()
                ui.notify(f"Added {len(proposed)} sample records to this session.", type="positive")

            with ui.row().classes("gap-2"):
                primary_button("Validate and add sample rows", on_click=stage)
                action("Cancel", dialog.close)
        dialog.open()

    with ui.row().classes("gap-2"):
        primary_button("Add sample record", on_click=editor)
        action("Import demo CSV", import_dialog)

    @ui.refreshable
    def records() -> None:
        selected = dataset.value
        columns = SCHEMAS[selected]
        term = (query.value or "").strip().lower()
        rows = [row for row in tables[selected] if any(term in value.lower() for value in row.values())]
        if not rows:
            empty_state("No matching records", "Clear your search or add a sample record.")
            return
        with surface_card().classes("overflow-hidden"):
            table = ui.table(columns=[{"name": field, "label": field.replace("_", " ").title(), "field": field}
                                      for field in columns], rows=rows, row_key=columns[0],
                             selection="single", pagination=8).classes("w-full min-w-0")
            with ui.row().classes("gap-2"):
                edit = action("Edit selected", lambda: editor(table.selected[0]))
                delete = action("Delete selected", lambda: confirm_remove(table.selected[0]))
            edit.disable()
            delete.disable()

            def update_actions() -> None:
                edit.set_enabled(bool(table.selected))
                delete.set_enabled(bool(table.selected))

            table.on_select(update_actions)

    dataset.on_value_change(lambda: records.refresh())
    query.on_value_change(lambda: records.refresh())
    records()
