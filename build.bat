@echo off
REM Ejecutar este script desde la raiz del proyecto (donde esta app.py)
python -m PyInstaller ^
    --clean ^
    --windowed ^
    --onedir ^
    --icon=helmet_pro.ico ^
    --name "Articulos Militares El John" ^
    --add-data "templates;templates" ^
    --add-data "static;static" ^
    app.py

pause
