@echo off
setlocal
pushd "%~dp0" || exit /b 1
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0start_altrail.ps1" %*
set "ALTRAIL_START_RESULT=%ERRORLEVEL%"
popd
if not "%ALTRAIL_START_RESULT%"=="0" pause
exit /b %ALTRAIL_START_RESULT%
