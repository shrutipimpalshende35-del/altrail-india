# ALTRAIL INDIA frontend guide

This guide documents the original frontend preview from Phases 3.3–3.9. The current dashboard uses the backend for normal journey searches. See the [integration guide](INTEGRATION_GUIDE.md) for the production path, or choose **Open demo preview** to exercise the original fictional cards and comparison.

## Where the code lives

| File | Responsibility |
| --- | --- |
| `app.py` | Starts NiceGUI on loopback with reload disabled. NiceGUI supplies the FastAPI application. |
| `frontend/layout.py`, `navigation.py` | Build the persistent shell, route sidebar actions to page functions, and refresh the main panel after a navigation change. |
| `frontend/theme.py`, `components.py` | Reuse the ALTRAIL palette, headings, card styles, notices, buttons, and empty states. The logo loader recognises approved individual files named `logo-on-dark.svg`, `logo-on-dark.png`, `logo.svg`, `logo.png`, or `logo.webp` in `assets/branding/`. |
| `frontend/dashboard.py`, `state.py` | Build the planner. Keep validation and per-page data objects separate from rendering. |
| `frontend/services.py` | Defines the async search submission contract and a disconnected adapter. |
| `frontend/demo_data.py`, `journeys.py` | Store fictional journeys and render search previews, station timelines, fares, and comparison charts. |
| `frontend/accounts.py` | Build login, registration, guest settings, saved sample journeys, and search history. |
| `frontend/admin.py` | Builds the session-local admin workspace and validates pasted CSV before adding sample rows. |
| `frontend/insights.py` | Builds train exploration, analytics charts and empty states, and Help & About. |
| `tests/test_frontend_milestone.py` | Verifies input rules, sample data calculations, preview actions, and isolation. |

## Follow a search through the code

1. `PlannerOptions` is a dataclass. It lists related values such as source, date, budget, and preferred class in one Python object.
2. NiceGUI’s `.bind_value()` connects a field to an attribute on that object. Selecting a station changes the matching attribute. The swap callback exchanges the two field values.
3. `validate_search()` checks station codes, date, budget, numeric limits, travel class, and preference. It returns a short error message when an input needs correction.
4. The submit callback awaits the search service. The current adapter returns the disconnected-service message. `SessionState.remember_search()` makes a copy so editing the planner later leaves the original request unchanged.
5. The layout refreshes the results panel. The separately opened demo reads `JOURNEYS`, sorts and filters those fixed examples, and displays the sample data notice throughout results, details, and comparison.

## Session state and reused components

`render_application()` creates an independent `SessionState` for every new page client. Lists created with `default_factory` give each page its own history, saved items, and comparison. Sidebar navigation refreshes the main panel inside the same page, which preserves those values and the theme. Reloading starts a fresh page session. Login and registration field contents are transient and are never written to browser storage or files.

Callbacks pass actions between components. For example, a journey card passes its journey key to the layout’s detail callback. The details page looks up that key, and the comparison page reads the selected keys from the same session. A `with` block puts subsequent NiceGUI components inside a card, row, or dialog.

## When backend development begins

- Add FastAPI request and response models, validate again server-side, and replace the disconnected adapter with calls to the route service. Return real results through a dedicated results collection. Keep fictional fixtures as a separate preview and as test data.
- Replace the Train Explorer fixture lookup with queries against validated railway datasets in SQLite. Supply dated train legs, timezone-aware times, source information, and explicit missing fare or availability fields.
- Move account actions and data persistence behind authenticated APIs. Hash passwords server-side and check ownership for saved journeys, preferences, notification delivery, and history.
- Protect imports and edits with server-side admin authorization. Record the data source, validate the entire import, write in a transaction, and audit the change. Connect Plotly to validated analytics queries.
