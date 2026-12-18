@echo off
rem Usage: setup.cmd C:/lean/practice [-RepoName name] [-Lake path\to\lake.exe] [-SkipGitHub] [-SkipDiagnostics]
if "%~1"=="" (
  echo Usage: setup.cmd ^<LeanProjectPath^> [-RepoName name] [-Lake lake.exe] [-SkipGitHub] [-SkipDiagnostics]
  echo Example: setup.cmd C:/lean/practice
  exit /b 1
)
set "LP=%~1"
shift
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup.ps1" -LeanProject "%LP%" %1 %2 %3 %4 %5 %6 %7 %8
