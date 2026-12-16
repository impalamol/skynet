@echo off
rem Skynet upgrade, step 2 (written by Claude at Amol's request, 15 Dec 2026)
rem pull qwen3:4b (fits a 4 GB GPU) and compare it with his current brain. Output: upgrade_step2.log
cd /d "%~dp0"
set PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe
echo === %date% %time% === > upgrade_step2.log
echo === 1/2  ollama pull qwen3:4b === >> upgrade_step2.log
ollama pull qwen3:4b >> upgrade_step2.log 2>&1
echo ollama exit code %errorlevel% >> upgrade_step2.log
echo === 2/2  benchmark gemma3:4b qwen3:4b === >> upgrade_step2.log
"%PY%" -u -X utf8 benchmark.py gemma3:4b qwen3:4b >> upgrade_step2.log 2>&1
echo benchmark exit code %errorlevel% >> upgrade_step2.log
echo done > upgrade_step2.done
