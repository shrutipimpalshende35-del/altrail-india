# Team setup on Windows

Use the Python version and pinned dependencies described in the [README](README.md). In Windows CMD, create a virtual environment and install dependencies in it.

```cmd
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

For imported mode, place the pinned source files in `data/real_railway/` and the station GeoJSON in `data/nationwide_sources/` using the [dataset guide](REAL_DATASET_GUIDE.md) and [nationwide upgrade report](NATIONWIDE_DATABASE_UPGRADE.md). Run `SETUP_ALTRAIL_INDIA.bat` to create the environment, initialize the local account database and import the bundled timetable and station directory. Then run `START_ALTRAIL_INDIA.bat` and open [the dashboard](http://127.0.0.1:8080/) or [API documentation](http://127.0.0.1:8081/docs). To use the synthetic timetable, run `START_ALTRAIL_INDIA.bat -Synthetic`.

Run the test suite with `.venv\Scripts\python.exe -m pytest -q`. Tests create temporary databases. Team members can create their own local account. Follow the [startup guide](STARTUP_GUIDE.md) to stop servers before changing modes.
