"""Run the ALTRAIL INDIA dashboard locally."""

import os

from nicegui import app, ui
from frontend.browser_session import SameOrigin, browser_settings

from frontend.layout import render_integrated_application


@app.get("/health")
def frontend_health() -> dict:
    return {"status": "ok", "service": "altrail-india-frontend",
            "dataset_mode": os.environ.get("ALTRAIL_TIMETABLE_MODE", "synthetic")}


if __name__ == "__main__":
    port = int(os.environ.get("ALTRAIL_FRONTEND_PORT", "8080"))
    origins, secret, cookie = browser_settings(port=port)
    app.add_middleware(SameOrigin, origins=origins)
    ui.run(
        render_integrated_application,
        title="ALTRAIL INDIA",
        host="127.0.0.1",
        port=port,
        reload=False,
        show=False,
        storage_secret=secret,
        session_middleware_kwargs=cookie,
    )
