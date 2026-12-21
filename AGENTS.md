# Development instructions

## Scope and workflow

- Work inside the ALTRAIL_INDIA workspace. Ask the user before destructive operations, and do not modify or delete files outside the workspace.
- Follow [PROJECT_PLAN.md](PROJECT_PLAN.md) one phase at a time. Implement only the phase the user requests and verify its deliverables before reporting completion.
- Keep Python code beginner-friendly and modular. Use descriptive names and small, focused functions. Explain important functions, their inputs and outputs, and the programming concepts they illustrate.
- Keep the NiceGUI frontend, FastAPI-based backend, SQLite access, and route algorithms in separate modules. Use Pandas, NumPy, and Plotly where the plan calls for them.
- Build the interface in Python with NiceGUI. Do not use Streamlit, React, Vite, or manually written HTML, CSS, or JavaScript.
- Write original project code. Do not reuse previous SmartRail source code.

## ALTRAIL Signature design

- Follow [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) for the official tagline, palette, typography, layout, and accessibility rules. Build frontend pages with the shared `frontend` package.
- Use approved logo files from `assets/branding/` as supplied. Preserve artwork and proportions, and use the ALTRAIL INDIA wordmark as text when an approved asset is unavailable.
- Use NiceGUI components, supported utility classes, and Python-defined styling. Check shared components in both light and dark modes.

## Data and security

- Label demonstration data on screens that display timetables, fares, or availability. Treat schedules and availability as simulated and label estimated fares.
- Use parameterized SQL for all user-supplied values. Allowlist SQL identifiers when a query needs a selectable sort column.
- Store only password hashes produced by a password-hashing library. Keep passwords and session secrets out of version control.
- Enforce account ownership and admin permissions in backend operations, including when the interface hides controls.

## Testing and handoffs

- Test every completed module with Pytest. Use deterministic demonstration fixtures and temporary SQLite databases for automated tests.
- Test date rollovers, missed or too-short connections, equal scores, and invalid station input when the relevant modules are built.
- Check desktop and narrow layouts in Microsoft Edge when delivering interface phases.
- At each handoff, describe the completed work, how it was verified, and the main concepts a student should understand. Stop at the requested phase boundary.

## Phase 3.1 boundary

Update the brand documentation and create reusable frontend foundations with the existing `.venv`. Verify module imports and component tests. Defer dashboard assembly, backend, database, route algorithms, and authentication to later phases. Keep railway statistics and availability out of these foundations.
