@echo off
cd /d "%~dp0"
REM Construit TabToPDF.exe (a lancer sur Windows)
REM Python 3.10.0 exact est bugge avec PyInstaller : il faut 3.10.1 ou plus recent.

py -c "import sys; sys.exit(0 if sys.version_info >= (3,10,1) else 1)"
if errorlevel 1 (
    echo.
    echo ERREUR : ta version de Python est trop ancienne ou bugguee pour PyInstaller.
    echo Installe Python 3.12 depuis https://www.python.org/downloads/ ^(coche "Add to PATH"^)
    echo puis relance ce script.
    pause
    exit /b 1
)

py -m pip install --upgrade pip
py -m pip install --upgrade playwright reportlab pymupdf pyinstaller
if errorlevel 1 goto fail

py -m PyInstaller --noconfirm --clean --onefile --windowed --name TabToPDF --collect-all playwright --collect-all pymupdf tab2pdf_gui.py
if errorlevel 1 goto fail

echo.
echo Termine : dist\TabToPDF.exe
pause
exit /b 0

:fail
echo.
echo ERREUR pendant la construction : copie le message ci-dessus et envoie-le moi.
pause
exit /b 1
