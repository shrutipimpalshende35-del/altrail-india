@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "SSLKEYLOGFILE="
if exist ".venv\Scripts\python.exe" goto :validate
where py >nul 2>nul
if errorlevel 1 goto :fallback
py -3.13 -m venv .venv
if not errorlevel 1 goto :validate
:fallback
python -c "import sys; assert sys.version_info[:2] == (3, 13)" || goto :failed
python -m venv .venv || goto :failed
:validate
.venv\Scripts\python.exe -c "import sys; assert sys.version_info[:2] == (3, 13) and sys.prefix != sys.base_prefix" || goto :failed
.venv\Scripts\python.exe -m pip install --no-compile --disable-pip-version-check -r requirements.txt || goto :failed
.venv\Scripts\python.exe -m pip check || goto :failed
.venv\Scripts\python.exe -m database.seed || goto :failed
if /i "%~1"=="-Synthetic" goto :done
if not exist "data\real_railway\stations.json" goto :missing
if not exist "data\real_railway\trains.json" goto :missing
if not exist "data\nationwide_sources\IR_Stations_Merged.geojson" goto :missing
.venv\Scripts\python.exe -m database.railway_import || goto :failed
:done
echo Setup complete. Run START_ALTRAIL_INDIA.bat, or START_ALTRAIL_INDIA.bat -Synthetic for demonstration mode.
popd
exit /b 0
:missing
echo Required licensed timetable or station directory files are missing. See REAL_DATASET_GUIDE.md, or use setup with -Synthetic.
:failed
echo Setup failed. Review the error above and TEAM_SETUP_GUIDE.md.
popd
exit /b 1
