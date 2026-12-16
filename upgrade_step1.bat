@echo off
rem Skynet upgrade, step 1 (written by Claude at Amol's request, 15 Dec 2026)
rem 1. memory by meaning needs the small embedding model
rem 2. the brain benchmark measures every model on this PC and writes benchmark_report.txt
rem All output goes to upgrade_step1.log so Claude can read what happened.
cd /d "%~dp0"
set PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe
if not exist "%PY%" set PY=py -3.11
echo === %date% %time% === > upgrade_step1.log
echo === 1/2  ollama pull nomic-embed-text === >> upgrade_step1.log
ollama pull nomic-embed-text >> upgrade_step1.log 2>&1
echo ollama exit code %errorlevel% >> upgrade_step1.log
echo === 2/2  benchmark with %PY% === >> upgrade_step1.log
"%PY%" -X utf8 benchmark.py >> upgrade_step1.log 2>&1
echo benchmark exit code %errorlevel% >> upgrade_step1.log
echo done > upgrade_step1.done
