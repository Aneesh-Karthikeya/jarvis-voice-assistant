@echo off
setlocal
title Installing Jarvis
cd /d "%~dp0"
set "PYTHON_URL=https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%%2B20261215-x86_64-pc-windows-msvc-install_only.tar.gz"
set "PYTHON_SHA=b5bd28026facbca690b9bd546d98e638a1fa9351298de0896f0d31073c4e7a81"
set "SYS=%SystemRoot%\System32"

if not exist "install.py" (
    echo Please unzip the whole folder first: right-click the zip file, choose "Extract All",
    echo and then double-click "Install Jarvis" in the new folder.
    goto stop
)
if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" (
    echo Jarvis needs a normal 64-bit PC. This one has another kind of processor.
    goto stop
)

echo Installing Jarvis in this folder:
echo   %CD%
echo Nothing is installed anywhere else. If it gets interrupted, just start it again.

rem A small Python of its own, so that it doesn't matter whether this PC has one.
if exist "python\python.exe" goto environment
echo.
echo == Python ^(45 MB^)
if not exist ".temp" mkdir ".temp"
"%SYS%\curl.exe" --location --fail --retry 8 --retry-all-errors --silent --show-error --output ".temp\python.tar.gz" "%PYTHON_URL%"
if errorlevel 1 (
    echo The download didn't work. Please check the internet connection and start this again.
    goto stop
)
"%SYS%\certutil.exe" -hashfile ".temp\python.tar.gz" SHA256 | "%SYS%\findstr.exe" /i /c:"%PYTHON_SHA%" >nul
if errorlevel 1 (
    del ".temp\python.tar.gz"
    echo The download arrived damaged, so it was not used. Please start this again.
    goto stop
)
"%SYS%\tar.exe" -xf ".temp\python.tar.gz"
if errorlevel 1 (
    echo Python could not be unpacked. Is there enough free space?
    goto stop
)
del ".temp\python.tar.gz"

:environment
rem It only works in its place, so it is adjusted if the folder was moved. What was downloaded stays.
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>nul
if not errorlevel 1 goto parts
"python\python.exe" -m venv ".venv" >nul 2>nul
".venv\Scripts\python.exe" -c "import sys; sys.exit(sys.version_info[:2] != (3, 12))" >nul 2>nul
if not errorlevel 1 goto parts
"python\python.exe" -m venv --clear ".venv"
if errorlevel 1 (
    echo Python could not be prepared in this folder.
    goto stop
)

:parts
".venv\Scripts\python.exe" install.py --new
if errorlevel 1 goto stop
echo.
echo Jarvis is ready. He is starting now, which takes about half a minute the first time.
echo Then click "Learn my voice", so that he listens only to you.
start "" ".venv\Scripts\pythonw.exe" main.py
echo.
pause
exit /b 0

:stop
echo.
pause
exit /b 1
