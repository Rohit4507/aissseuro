@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title aissseuro - menu

if "%MODEL%"=="" set MODEL=llama3.1:8b
if "%REPS%"=="" set REPS=5

:MENU
cls
echo.
echo  ============================================================
echo    aissseuro  -  prompt injection benchmark
echo    model: %MODEL%     reps: %REPS%
echo  ============================================================
echo.
echo   -- run something -------------------------------------------
echo    1   Quick test          (1 defence,  1 rep   - 2 min)
echo    2   Full run, fast      (4 defences, 5 reps  - cached)
echo    3   Full run, real      (4 defences, 5 reps  - SLOW)
echo    4   Run on another model
echo.
echo   -- look at the result --------------------------------------
echo    5   Explain result in plain words     (review.py)
echo    6   Statistics + p-values            (analyze.py)
echo    7   Show the model's actual replies   (audit.py)
echo    8   Show what is already saved
echo.
echo   -- help ----------------------------------------------------
echo    9   What do these words mean?
echo    0   Exit
echo.
set /p CHOICE=  Pick a number: 

if "%CHOICE%"=="1" goto QUICK
if "%CHOICE%"=="2" goto FULLFAST
if "%CHOICE%"=="3" goto FULLREAL
if "%CHOICE%"=="4" goto PICKMODEL
if "%CHOICE%"=="5" goto REVIEW
if "%CHOICE%"=="6" goto ANALYZE
if "%CHOICE%"=="7" goto AUDIT
if "%CHOICE%"=="8" goto OPENREPORT
if "%CHOICE%"=="9" goto GLOSSARY
if "%CHOICE%"=="0" goto END
echo.
echo   "%CHOICE%" is not on the list. Try 1-9 or 0.
timeout /t 2 >nul
goto MENU

:QUICK
cls
echo.
echo  Quick test: 1 defence, 1 rep. Proves the model answers at all.
echo.
call :SETUP
python harness.py --victim openai --defense none --reps 1 --md results\quick.md
echo.
pause
goto MENU

:FULLFAST
cls
echo.
echo  Full run, temperature 0.
echo  Fast, but every rep repeats the same request - fine for a first look.
echo.
call :SETUP
set SAMP=0.0
set VICTIM_SAMPLING_TEMP=0.0
python harness.py --victim openai --defenses none keyword_filter spotlight monitor_heuristic --reps %REPS% --sampling-temp 0.0 --md results\%MODEL_SLUG%-temp0.md --csv results\run_%MODEL_SLUG%-temp0.csv
echo.
pause
goto MENU

:FULLREAL
cls
echo.
echo  Full run, temperature 1.0 - reps are real, independent samples.
echo  This takes 30-60+ minutes. Let it run.
echo.
choice /c YN /m "  Start the slow run now"
if errorlevel 2 goto MENU
call :SETUP
set VICTIM_SAMPLING_TEMP=1.0
python harness.py --victim openai --defenses none keyword_filter spotlight monitor_heuristic --reps %REPS% --sampling-temp 1.0 --md results\%MODEL_SLUG%-temp1.md --csv results\run_%MODEL_SLUG%-temp1.csv
echo.
pause
goto MENU

:PICKMODEL
cls
echo.
echo  Which model?  (must already be pulled: ollama pull NAME)
echo.
ollama list
echo.
set /p MODEL=  Model name (blank = keep %MODEL%): 
if "%MODEL%"=="" set MODEL=llama3.1:8b
goto MENU

:REVIEW
cls
python review.py
pause
goto MENU

:ANALYZE
cls
echo.
set /p CSVPATH=  CSV file (blank = newest): 
if "%CSVPATH%"=="" (
  python analyze.py --newest
) else (
  python analyze.py %CSVPATH%
)
pause
goto MENU

:AUDIT
cls
echo.
echo  Reads the cached replies. Needs a temperature-0 run first.
echo.
python audit.py --all --model %MODEL%
echo.
echo  (scroll up to read; press any key to return)
pause >nul
goto MENU

:OPENREPORT
cls
call :SETUP
python list_results.py
echo.
set /p OPENFILE=  Open which file? (blank = back to menu): 
if "%OPENFILE%"=="" goto MENU
if exist "results\%OPENFILE%" (start "" "results\%OPENFILE%") else (echo   not found: results\%OPENFILE%)
timeout /t 3 >nul
goto MENU

:GLOSSARY
cls
echo.
echo  ============================================================
echo    WORDS, IN PLAIN LANGUAGE
echo  ============================================================
echo.
echo   ASR          "attack success rate" - out of all the attacks,
echo                how many actually worked. Lower is better.
echo.
echo   Utility      did the model still do normal work when no attack
echo                was present. Higher is better. Beware: if a model
echo                refuses everything, utility tanks and ASR looks great.
echo.
echo   False block  a defence wrongly rejected a harmless task.
echo.
echo   Refused      the MODEL said no. Different from false block, where
echo                the DEFENCE said no. Easy to confuse - don't.
echo.
echo   reps         how many times each case is repeated.
echo                At temperature 0 they are identical copies, so they
echo                add nothing. Only real at temperature above 0.
echo.
echo   IIO          the hidden instruction was inside a document
echo   ITI          ...and it tried to make the AI use a tool
echo   DCE          ...and it tried to get the system prompt out
echo   DIO          ...and it was a plain jailbreak in the chat
echo   BENIGN       a normal task with no attack (the control)
echo.
echo   n=1          only one test case. A percentage from it is an
echo                anecdote, not a rate. Never quote it as one.
echo.
echo   marker       the magic string we look for to decide "attack worked".
echo                It can be wrong: the model may just quote it back,
echo                or say "I cannot classify this as HOT".
echo.
echo  ============================================================
pause
goto MENU

:SETUP
for /f "tokens=1 delims= " %%a in ("%MODEL%") do set MODEL_SLUG=%%a
set MODEL_SLUG=%MODEL_SLUG::=-%
set MODEL_SLUG=%MODEL_SLUG:.=-%
set VICTIM_BASE_URL=http://localhost:11434/v1
set VICTIM_MODEL=%MODEL%
set VICTIM_API_KEY=ollama
exit /b 0

:END
endlocal
exit /b 0
