"""Authenticated railway maintenance, CSV staging, and import review."""

import json

from nicegui import ui

from .components import action, empty_state, heading, notice, primary_button, surface_card
from .connected_pages import confirm_action, remote_panel
from .services import ApiError

RECORDS = {
    "stations": ("code", "name", "city"),
    "trains": ("code", "name"),
    "fares": ("train_code", "source", "destination", "travel_class", "amount_paise"),
}
KEY_COUNT = {"stations": 1, "trains": 1, "fares": 4}
CSV_TABLES = {"stations", "trains", "train_stops", "service_days", "fares"}


def administration(api):
    heading("Railway Administration", level=1)
    if not api.user or api.user["role"] != "admin":
        notice("Administrator sign-in is required.")
        return
    if api.imported:
        notice("Imported timetables are managed through the offline importer.")

        def import_summary(report):
            with surface_card():
                heading("Snapshot validation")
                ui.link("Dataset repository", report["source"], new_tab=True)
                ui.label(f"Snapshot imported {report['imported_at'][:10]} UTC · {report['status']}")
                for key, value in report["counts"].items():
                    ui.label(f"{key.replace('_', ' ').capitalize()} · {value:,}")
        remote_panel(lambda: api.request("GET", "/admin/imports"), import_summary)
        return
    notice("Changes affect the local synthetic dataset. The backend verifies permissions and record references.")
    table = ui.select(["stations", "trains", "fares", "Schedules", "CSV import", "Import logs"],
                      value="stations", label="Manage").props("outlined").classes("max-w-md")

    def editor(dataset, row=None):
        with ui.dialog() as dialog, surface_card().classes("max-w-xl"):
            heading("Edit record" if row else "Add record")
            inputs = {}
            for index, name in enumerate(RECORDS[dataset]):
                field = ui.input(name.replace("_", " ").capitalize(), value=str(row[name]) if row else "").props("outlined")
                if row and index < KEY_COUNT[dataset]:
                    field.disable()
                inputs[name] = field
            status = ui.label().props("role=status")

            async def save():
                try:
                    await api.request("PUT" if row else "POST", f"/admin/records/{dataset}",
                                      body={name: field.value for name, field in inputs.items()})
                    dialog.close()
                    active.refresh()
                    ui.notify("Railway record saved.", type="positive")
                except ApiError as error:
                    status.set_text(str(error))
            with ui.row().classes("gap-2"):
                primary_button("Save record", on_click=save)
                action("Cancel", dialog.close)
        dialog.open()

    def show_table(dataset, rows):
        if not rows:
            empty_state("No records", "Add a valid record to begin.")
            return
        columns = [{"name": name, "field": name, "label": name.replace("_", " ").title()} for name in RECORDS[dataset]]
        enriched = [dict(row, row_id=i) for i, row in enumerate(rows)]
        with surface_card().classes("overflow-hidden"):
            grid = ui.table(columns=columns, rows=enriched, row_key="row_id", selection="single",
                            pagination=8).classes("w-full min-w-0")
            query = ui.input("Filter records").props("outlined clearable")
            grid.bind_filter_from(query, "value")

            def edit_selected():
                if grid.selected:
                    editor(dataset, grid.selected[0])
                else:
                    ui.notify("Select a record first.", type="warning")

            async def delete_selected():
                if not grid.selected:
                    ui.notify("Select a record first.", type="warning")
                    return
                body = {name: grid.selected[0][name] for name in RECORDS[dataset]}
                try:
                    await api.request("DELETE", f"/admin/records/{dataset}", body=body)
                    active.refresh()
                    ui.notify("Record removed.", type="positive")
                except ApiError as error:
                    ui.notify(str(error), type="warning")

            with ui.row().classes("gap-2"):
                action("Edit selected record", edit_selected)
                confirm_action("Delete selected record", "Remove the selected synthetic railway record?", delete_selected)

    def schedules():
        with surface_card():
            heading("Train stops and operating days")
            ui.label("Load a train to edit its ordered stops. Keep positions consecutive and use HH:MM plus day offsets.")
            code = ui.input("Train identifier").props("outlined maxlength=12")
            days = ui.select({i: name for i, name in enumerate(
                ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
            )}, value=[], multiple=True, label="Operating days").props("outlined")
            stops = ui.textarea("Ordered stops (JSON)").props("outlined").classes("w-full")
            status = ui.label().props("role=status")
            loaded_code = None

            async def load():
                nonlocal loaded_code
                try:
                    data = await api.request("GET", f"/trains/{code.value.strip().upper()}/schedule")
                    loaded_code = data["train"]["code"]
                    days.set_value(sorted(data["train"]["weekdays"]))
                    rows = data["train"]["stops"]
                    for row in rows:
                        for field in ("arrival", "departure"):
                            if row[field]:
                                row[field] = row[field][:5]
                    stops.set_value(json.dumps(rows, indent=2))
                    status.set_text(f"Editing {loaded_code}.")
                except ApiError as error:
                    status.set_text(str(error))

            async def save():
                if loaded_code != code.value.strip().upper():
                    status.set_text("Load the train before saving its schedule.")
                    return
                try:
                    rows = json.loads(stops.value)
                    if not isinstance(rows, list):
                        raise ValueError
                except ValueError:
                    status.set_text("Enter a JSON array of ordered stop records.")
                    return
                try:
                    await api.request("PUT", f"/admin/schedules/{loaded_code}", body={"stops": rows, "weekdays": days.value})
                    status.set_text("Schedule saved.")
                except ApiError as error:
                    status.set_text(str(error))

            with ui.row().classes("gap-2"):
                action("Load schedule", load)
                confirm_action("Save schedule", "Replace the current stop and operating-day records for this train?", save)

    def csv_import():
        staged = {}
        with surface_card():
            heading("Import CSV dataset")
            ui.label("Upload stations.csv, trains.csv, train_stops.csv, service_days.csv and fares.csv. Conflicting records are rejected together.")
            status = ui.label().props("role=status").classes("whitespace-pre-line")

            async def stage(event):
                name = event.file.name
                if not name.endswith(".csv") or name[:-4] not in CSV_TABLES:
                    status.set_text("Use the five documented CSV file names.")
                    return
                try:
                    staged[name[:-4]] = await event.file.text("utf-8-sig")
                except UnicodeDecodeError:
                    status.set_text(f"{name} must be UTF-8.")
                    return
                status.set_text("Staged: " + ", ".join(sorted(staged)))

            ui.upload(multiple=True, max_files=5, max_file_size=400_000, auto_upload=True,
                      on_upload=stage).props('accept=".csv"').classes("w-full")

            async def send():
                if staged.keys() != CSV_TABLES:
                    status.set_text("Stage all five CSV files before importing.")
                    return
                try:
                    data = await api.request("POST", "/admin/imports", body={"tables": staged})
                    status.set_text(f"Accepted: {data['accepted']} · Rejected: {data['rejected']}")
                except ApiError as error:
                    errors = error.data.get("errors", [])
                    if errors:
                        counts = f"Accepted: {error.data['accepted']} · Rejected: {error.data['rejected']}"
                        status.set_text("\n".join([counts, *errors]))
                    else:
                        status.set_text(str(error))
            primary_button("Validate and import", on_click=send).classes("self-start")

    def show_logs(rows):
        if not rows:
            empty_state("No imports recorded", "A seed or CSV import creates a log entry.")
        for row in rows:
            with surface_card():
                heading(row["source"])
                ui.label(f"{row['created_at']} UTC · Accepted {row['accepted']} · Rejected {row['rejected']}")
                for error in json.loads(row["errors_json"]):
                    ui.label(error)

    @ui.refreshable
    def active():
        dataset = table.value
        if dataset in RECORDS:
            action("Add record", lambda: editor(dataset)).classes("self-start")
            remote_panel(lambda: api.request("GET", f"/admin/records/{dataset}"), lambda rows: show_table(dataset, rows))
        elif dataset == "Schedules":
            schedules()
        elif dataset == "CSV import":
            csv_import()
        else:
            remote_panel(lambda: api.request("GET", "/admin/imports"), show_logs)

    table.on_value_change(lambda: active.refresh())
    active()
