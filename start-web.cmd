@echo off
setlocal EnableExtensions DisableDelayedExpansion
if /I not "%~d0"=="D:" (
  echo Please extract NotebookLM Fleet Core to D: before launching.
  if "%~1"=="" pause
  exit /b 2
)
set "TEMP=%~dp0"
set "TMP=%~dp0"
set "PSModuleAnalysisCachePath=NUL"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start_web.ps1" %*
set "rc=%errorlevel%"
if not "%rc%"=="0" if "%~1"=="" pause
exit /b %rc%
