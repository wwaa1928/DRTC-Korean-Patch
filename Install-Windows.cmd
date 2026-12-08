@echo off
setlocal
pushd "%~dp0" || exit /b 1
where py.exe >nul 2>&1
if errorlevel 1 goto use_python
py -3 -X utf8 -m tools.windows_installer
goto finish

:use_python
where python.exe >nul 2>&1
if errorlevel 1 goto missing_python
python -X utf8 -m tools.windows_installer
goto finish

:missing_python
echo Install Python 3.10 or newer from https://www.python.org/downloads/windows/
set "DRTC_EXIT=1"
goto done

:finish
set "DRTC_EXIT=%errorlevel%"

:done
popd
if not "%DRTC_EXIT%"=="0" pause
exit /b %DRTC_EXIT%
