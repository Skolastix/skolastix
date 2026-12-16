@echo off
rem Lanceur de Klepsydrix (distribution autonome, plan_migration_multi_solver.md par. 3.3).
rem
rem Utile surtout pour l'archive PORTABLE (extraite telle quelle, sans installateur) : lit la
rem version active dans current.txt et la demarre avec pythonw.exe (aucune fenetre console ne
rem reste ouverte). L'installateur, lui, cree des raccourcis qui visent directement
rem current\python\pythonw.exe. Aucun droit administrateur, aucune ecriture hors de ce dossier
rem et de %LOCALAPPDATA%\Klepsydrix.
setlocal
set "ROOT=%~dp0"

if not exist "%ROOT%current.txt" (
  rem Premier lancement d'une archive portable : une seule version est presente.
  for /f "delims=" %%D in ('dir /b /ad "%ROOT%app-*" 2^>nul') do set "FOUND=%%D"
  if not defined FOUND (
    echo Aucun dossier app-* trouve a cote de ce fichier : archive incomplete.
    pause
    exit /b 1
  )
  >"%ROOT%current.txt" echo %FOUND%
)

set /p CURRENT=<"%ROOT%current.txt"
set "PYTHONW=%ROOT%%CURRENT%\python\pythonw.exe"
if not exist "%PYTHONW%" (
  echo Version active introuvable : %PYTHONW%
  pause
  exit /b 1
)

start "" "%PYTHONW%" -m klepsydrix_desktop %*
endlocal
