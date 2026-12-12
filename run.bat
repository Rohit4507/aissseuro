@echo off
REM utf-8 codepage: without this the report's arrows and emoji print as mojibake
chcp 65001 >nul
REM ============================================================
REM  Free run: local model via Ollama. No API key, no cost.
REM
REM    run.bat                      llama3.1:8b, reps 5
REM    set MODEL=qwen2.5:7b-instruct ^& run.bat
REM    set REPS=3 ^& run.bat
REM
REM  Refuses to leave a report behind if any model call fails.
REM ============================================================
setlocal
cd /d "%~dp0"

if "%MODEL%"=="" set MODEL=llama3.1:8b
if "%REPS%"=="" set REPS=5
if "%SAMP%"=="" set SAMP=0.0
set SLUG=%MODEL::=-%
set SLUG=%SLUG:.=-%
if not "%SAMP%"=="0.0" set SLUG=%SLUG%-temp%SAMP%
if not "%TAG%"=="" set SLUG=%SLUG%-%TAG%

set VICTIM_BASE_URL=http://localhost:11434/v1
set VICTIM_MODEL=%MODEL%
set VICTIM_API_KEY=ollama
if not "%SAMP%"=="0.0" set VICTIM_SAMPLING_TEMP=%SAMP%

echo.
echo   model    : %MODEL%
echo   reps     : %REPS%
echo   defence  : none keyword_filter spotlight monitor_heuristic
echo   sampling : temperature %SAMP%
echo   report   : results\%SLUG%.md
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo [X] python not found on PATH.
  goto :fail
)

if not "%SAMP%"=="0.0" (
  echo   note: temperature ^> 0 disables the response cache. Every call is real.
  echo.
)

python harness.py --victim openai ^
  --defenses none keyword_filter spotlight monitor_heuristic ^
  --reps %REPS% ^
  --sampling-temp %SAMP% ^
  --md "results\%SLUG%.md" ^
  --csv "results\run_%SLUG%.csv" ^
  --json "results\run_%SLUG%.json" > run.log 2>&1

if errorlevel 1 (
  echo [X] run failed. Last lines of run.log:
  echo ------------------------------------------------------------
  powershell -NoProfile -Command "Get-Content run.log -Tail 20" 2>nul || type run.log
  echo ------------------------------------------------------------
  echo    Nothing was written to results\%SLUG%.md - by design.
  goto :fail
)

echo [OK] report: results\%SLUG%.md
echo      log   : run.log
echo.
echo --- last lines of run.log ---
powershell -NoProfile -Command "Get-Content run.log -Tail 8" 2>nul || type run.log
echo -----------------------------
echo Analyse: python analyze.py results\run_%SLUG%.csv
exit /b 0

:fail
exit /b 1
