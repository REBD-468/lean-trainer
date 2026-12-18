@echo off
rem Usage: setup.cmd C:/lean/practice [-RepoName name] [-Lake path\to\lake.exe] [-SkipGitHub] [-SkipDiagnostics]
rem setup.cmd must stay in the project root, next to the "scripts" folder.
set "PS1=%~dp0scripts\setup.ps1"
if not exist "%PS1%" (
  echo [error] Cannot find "%PS1%".
  echo setup.cmd must be run from the lean-trainer project root, next to the "scripts" folder.
  echo Unzip the whole archive, then: cd /d ^<folder containing scripts^> and run setup.cmd again.
  exit /b 1
)
if "%~1"=="" (
  echo Usage: setup.cmd ^<LeanProjectPath^> [-RepoName name] [-Lake lake.exe] [-SkipGitHub] [-SkipDiagnostics]
  echo Example: setup.cmd C:/lean/practice
  exit /b 1
)
set "LP=%~1"
shift
powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -LeanProject "%LP%" %1 %2 %3 %4 %5 %6 %7 %8
