@echo off
rem TahtaPDF - Windows cift tikla baslatici (hata olursa pencere kapanmaz)
cd /d "%~dp0"
set QT_QPA_PLATFORM=
set PYTHONUTF8=1
if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" (
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" -u -X faulthandler main.py %*
) else (
    where py >nul 2>nul
    if %errorlevel%==0 (
        py -3.11 -u -X faulthandler main.py %*
    ) else (
        python -u -X faulthandler main.py %*
    )
)
if errorlevel 1 (
    echo.
    echo TahtaPDF hata kodu ile kapandi: %errorlevel%
    echo Gerekirse: py -3.11 -m pip install PyQt5 PyMuPDF
    pause
)
