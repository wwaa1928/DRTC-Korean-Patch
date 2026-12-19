@echo off
setlocal
pushd "%~dp0" || exit /b 1
"DRTC-KO\runtime\python.exe" -I -B -X utf8 "DRTC-KO\play.py"
if errorlevel 1 (
    echo DRTC Korean preview could not start. Please see the error above.
    pause
    popd
    exit /b 1
)
popd
