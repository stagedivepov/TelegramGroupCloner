@echo off
setlocal
cd /d "%~dp0"
py -3.12 -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt || exit /b 1
python -m pytest -q || exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed --name GroupCloner --icon app.ico --add-data "app.ico;." --version-file version.txt --collect-data customtkinter main.py || exit /b 1
powershell -NoProfile -Command "Compress-Archive -Path licenses,LICENSE -DestinationPath dist/ThirdPartyLicenses.zip -Force" || exit /b 1
echo Executavel em dist\GroupCloner.exe
